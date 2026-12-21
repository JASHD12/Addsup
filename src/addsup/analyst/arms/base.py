"""What every arm shares: the context it runs in, its result, prompts and messages."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from addsup.analyst.answer import FORMAT_RULES, Answer, AnswerError, parse_answer
from addsup.analyst.budget import Budget, BudgetExceeded, MeteredModel
from addsup.analyst.gateway import Message, Model, Params
from addsup.analyst.loop import AgentRun, run_agent
from addsup.analyst.question import Question
from addsup.analyst.tools import Tools
from addsup.analyst.trace import Tracer
from addsup.facts.model import parse_as_of
from addsup.service import Service

ArmStatus = Literal["ok", "over_cap", "no_answer", "step_limit", "invalid_structure", "dropped"]


def prompt(name: str, **fields: str) -> str:
    text = resources.files("addsup.analyst.prompts").joinpath(f"{name}.md").read_text("utf-8")
    return text.format(**fields) if fields else text


def prompt_hashes() -> dict[str, str]:
    """SHA-256 of every prompt file, for records and ``study/PROMPT_LOG.md``."""
    root = resources.files("addsup.analyst.prompts")
    out = {}
    for p in sorted(root.iterdir(), key=lambda p: p.name):
        if p.name.endswith(".md"):
            out[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


@dataclass
class ArmContext:
    model: Model
    service: Service
    cap: int = 12_000
    seed: int = 0
    votes: int = 5
    vote_temperature: float = 0.7
    thinking_available: bool = True
    sections: Path | None = None
    record_content: bool = True


@dataclass
class ArmResult:
    arm: str
    question_id: str
    status: ArmStatus
    answer: Answer | None
    tokens: int
    model_calls: int
    tool_calls: int = 0
    raw: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "arm": self.arm,
            "question_id": self.question_id,
            "status": self.status,
            "answer": self.answer.model_dump() if self.answer else None,
            "tokens": self.tokens,
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "raw": self.raw,
            "extra": self.extra,
        }


@dataclass
class Run:
    """The state of one answer: one budget and one tracer for every agent of the arm."""

    arm: str
    ctx: ArmContext
    question: Question
    budget: Budget
    model: MeteredModel
    tracer: Tracer
    tools: Tools
    tool_calls: int = 0

    def params(self, **kw: Any) -> Params:
        return Params(seed=self.ctx.seed, **kw)

    def user(self, text: str, **blocks: Any) -> Message:
        parts = [text, fence("task", self.question.task_block())]
        for kind, value in blocks.items():
            items = value if isinstance(value, list) else [value]
            parts.extend(fence(kind, json.dumps(v)) for v in items)
        return Message(role="user", content="\n\n".join(parts))

    def agent(
        self,
        system: str,
        user: Message,
        params: Params | None = None,
        tools: bool = True,
        name: str = "agent",
    ) -> AgentRun:
        sys_text = system if "ROLE: referencer" in system else f"{system}\n{FORMAT_RULES}"
        run = run_agent(
            self.model,
            [Message(role="system", content=sys_text), user],
            self.tools if tools else None,
            params or self.params(),
            self.tracer,
            name,
        )
        self.tool_calls += run.tool_calls
        return run

    def result(
        self, status: ArmStatus, answer: Answer | None, raw: str = "", **extra: Any
    ) -> ArmResult:
        return ArmResult(
            arm=self.arm,
            question_id=self.question.id,
            status=status,
            answer=answer,
            tokens=self.budget.spent,
            model_calls=self.budget.calls,
            tool_calls=self.tool_calls,
            raw=raw,
            extra=extra,
        )

    def finish(self, run: AgentRun, **extra: Any) -> ArmResult:
        if not run.finished:
            return self.result("step_limit", None, run.final, **extra)
        try:
            return self.result("ok", parse_answer(run.final), run.final, **extra)
        except AnswerError:
            return self.result("no_answer", None, run.final, **extra)


def fence(kind: str, body: str) -> str:
    return f"```{kind}\n{body}\n```"


@contextmanager
def _root(tracer: Tracer, arm: str, q: Question) -> Iterator[None]:
    with tracer.span(f"answer {arm}", addsup__arm=arm, addsup__question_id=q.id):
        yield


ArmFn = Callable[[Run], ArmResult]


def execute(arm: str, fn: ArmFn, ctx: ArmContext, q: Question) -> ArmResult:
    """Run one arm on one question under one cap; a cap reached ends it as ``over_cap``."""
    budget = Budget(ctx.cap)
    tracer = Tracer(
        record_content=ctx.record_content,
        addsup__arm=arm,
        addsup__question_id=q.id,
        gen_ai__request__model=ctx.model.name,
    )
    tools = Tools(ctx.service, parse_as_of(q.as_of), ctx.sections)
    run = Run(arm, ctx, q, budget, MeteredModel(ctx.model, budget), tracer, tools)
    try:
        with _root(tracer, arm, q):
            res = fn(run)
    except BudgetExceeded:
        res = run.result("over_cap", None)
    res.trace = tracer.to_dicts()
    return res


def parse_or_none(text: str) -> Answer | None:
    try:
        return parse_answer(text)
    except AnswerError:
        return None
