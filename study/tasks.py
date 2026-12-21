"""Study 1 as Inspect tasks (T211): the arms as solvers, the checker as scorer.

    uv run inspect eval study/tasks.py@study1 --model addsup/fake -T arm=V1 -T dev=true
    uv run inspect view

Each sample is one question. The solver runs the arm on the task's model in a worker
thread (our arms are plain synchronous functions); the scorer is the checker, with no
trained part (rule 11). The log keeps the arm's full trace in the sample's store.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import anyio.to_thread
from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import ChatMessageAssistant, ModelOutput, get_model
from inspect_ai.scorer import Score, Scorer, Target, mean, scorer
from inspect_ai.solver import Generate, Solver, TaskState, solver

import addsup.analyst.inspect_provider  # noqa: F401  (registers addsup/fake)
from addsup.analyst.arms import ARMS, ArmContext, ArmResult, run_arm
from addsup.analyst.inspect_bridge import ActiveInspectModel
from addsup.analyst.question import Question, demo_questions
from addsup.analyst.score import score
from addsup.service import Service

_SERVICES: dict[str, Service] = {}


def service(snapshot: str) -> Service:
    if snapshot not in _SERVICES:
        _SERVICES[snapshot] = Service.load(snapshot)
    return _SERVICES[snapshot]


def load_questions(path: str | None, dev: bool) -> list[Question]:
    if path is None:
        return demo_questions()
    p = Path(path)
    if p.suffix in (".yaml", ".yml"):
        from study.questions import read_questions

        qs = read_questions(p)
    else:
        qs = [Question.model_validate(json.loads(x)) for x in p.read_text().splitlines() if x]
    return [q for q in qs if (q.split == "dev") == dev]


def samples(questions: list[Question]) -> list[Sample]:
    return [
        Sample(
            id=q.id,
            input=q.text(),
            metadata={"question": q.model_dump(), "company": q.company, "template": q.template},
        )
        for q in questions
    ]


@solver
def arm_solver(arm: str, snapshot: str, cap: int, seed: int = 0, votes: int = 5) -> Solver:
    async def solve(state: TaskState, generate: Generate) -> TaskState:
        q = Question.model_validate(state.metadata["question"])
        ctx = ArmContext(
            model=ActiveInspectModel(get_model()),
            service=service(snapshot),
            cap=cap,
            seed=seed,
            votes=votes,
        )
        result: ArmResult = await anyio.to_thread.run_sync(run_arm, arm, ctx, q)
        state.store.set("arm_result", result.to_dict())
        state.store.set("trace", result.trace)
        text = result.answer.model_dump_json() if result.answer else ""
        state.output = ModelOutput.from_message(ChatMessageAssistant(content=text))
        state.messages.append(state.output.message)
        return state

    return solve


@scorer(
    metrics={
        "contradicted_share": [mean()],
        "required_verified": [mean()],
        "unlisted": [mean()],
        "ok": [mean()],
    }
)
def checker_scorer(snapshot: str) -> Scorer:
    async def do_score(state: TaskState, target: Target) -> Score:
        from addsup.analyst.answer import Answer

        q = Question.model_validate(state.metadata["question"])
        raw: dict[str, Any] = state.store.get("arm_result") or {}
        answer = Answer.model_validate(raw["answer"]) if raw.get("answer") else None
        result = ArmResult(
            arm=raw.get("arm", ""),
            question_id=q.id,
            status=raw.get("status", "no_answer"),
            answer=answer,
            tokens=raw.get("tokens", 0),
            model_calls=raw.get("model_calls", 0),
            tool_calls=raw.get("tool_calls", 0),
        )
        s, verdicts = score(service(snapshot), q, result)
        share = s.contradicted_share
        return Score(
            value={
                "contradicted_share": share if share is not None else 0.0,
                "required_verified": s.required_verified / s.required if s.required else 0.0,
                "unlisted": float(s.unlisted),
                "ok": 1.0 if s.status == "ok" else 0.0,
            },
            answer=answer.prose if answer else "",
            explanation=json.dumps(s.reasons),
            metadata={
                "score": s.model_dump(),
                "checkable": s.verified + s.contradicted,
                "verdicts": [v.model_dump(mode="json") for v in verdicts],
            },
        )

    return do_score


@task
def study1(
    arm: str = "V1",
    dev: bool = True,
    questions: str | None = None,
    snapshot: str | None = None,
    cap: int = 12_000,
    seed: int = 0,
    votes: int = 5,
) -> Task:
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm}")
    snap = snapshot or os.environ.get("ADDSUP_SNAPSHOT") or "demo"
    qs = load_questions(questions, dev)
    return Task(
        dataset=MemoryDataset(samples(qs), name=f"study1-{'dev' if dev else 'test'}"),
        solver=arm_solver(arm, snap, cap, seed, votes),
        scorer=checker_scorer(snap),
        metadata={"arm": arm, "snapshot": snap, "cap": cap, "seed": seed},
    )
