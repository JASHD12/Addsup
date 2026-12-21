"""The replay set (T601): model requests recorded from the analyst on development
companies, replayed in three shapes.

Recording wraps the model the arms call, so every request is captured exactly as sent:
messages, tools and parameters. Offline the recorded model is the fake; for the study the
recording comes from the Study 1 development run on the real model (``--model`` of
``scripts/serving.py record``). Study companies are refused (rule 11: the serving study
uses development companies only).

Shapes:

- ``repeated``: requests of one company, back to back (prefix caching should help).
- ``mixed``: requests of all companies, interleaved round-robin.
- ``burst``: the mixed order, all arriving at once.

Each request has an arrival offset in seconds; ``repeated`` and ``mixed`` arrive at a
steady rate, ``burst`` at zero.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from addsup.analyst.arms import ArmContext, run_arm
from addsup.analyst.arms.v6 import RefAnswer
from addsup.analyst.gateway import Completion, Message, Model, Params, ToolSpec, to_openai
from addsup.analyst.question import Question
from addsup.service import Service

SHAPES = ("repeated", "mixed", "burst")
CONSTRAINTS = (None, "free", "json", "grammar")
REF_SCHEMA: dict[str, Any] = RefAnswer.model_json_schema()


@dataclass
class Request:
    id: str
    company: str
    arm: str
    question_id: str
    step: int
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    params: dict[str, Any]
    prompt_chars: int
    arrival: float = 0.0

    def openai_body(
        self, model: str, stream: bool = True, constraint: str | None = None
    ) -> dict[str, Any]:
        """The chat completions body, as the gateway would send it.

        ``constraint`` overrides the recorded output constraint for comparison 4, on the
        steps that carried one (the write step of arm V6): ``free`` drops it, ``json``
        asks for the JSON schema of V6's reference answer, ``grammar`` keeps V6's grammar.
        """
        body: dict[str, Any] = {
            "model": model,
            "messages": self.messages,
            "temperature": self.params.get("temperature", 0.0),
            "stream": stream,
            "chat_template_kwargs": {"enable_thinking": bool(self.params.get("thinking"))},
        }
        if self.params.get("max_tokens"):
            body["max_tokens"] = self.params["max_tokens"]
        if self.params.get("seed") is not None:
            body["seed"] = self.params["seed"]
        if self.tools:
            body["tools"] = self.tools
        grammar = self.params.get("grammar")
        schema = self.params.get("json_schema")
        if constraint not in CONSTRAINTS:
            raise ValueError(f"constraint {constraint!r}")
        if self.constrained and constraint == "free":
            grammar = schema = None
        elif self.constrained and constraint == "json":
            grammar, schema = None, REF_SCHEMA
        if grammar:
            body["structured_outputs"] = {"grammar": grammar}
        elif schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": schema},
            }
        if stream:
            body["stream_options"] = {"include_usage": True}
        return body

    @property
    def constrained(self) -> bool:
        return bool(self.params.get("grammar") or self.params.get("json_schema"))


@dataclass
class RecordingModel:
    inner: Model
    company: str = ""
    arm: str = ""
    question_id: str = ""
    requests: list[Request] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.inner.name

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        msgs = to_openai(messages)
        self.requests.append(
            Request(
                id=f"{self.question_id}-{self.arm}-{len(self.requests)}",
                company=self.company,
                arm=self.arm,
                question_id=self.question_id,
                step=len(self.requests),
                messages=msgs,
                tools=[t.openai() for t in tools],
                params=params.model_dump(exclude_none=True),
                prompt_chars=sum(len(json.dumps(m)) for m in msgs),
            )
        )
        return self.inner.complete(messages, tools, params)


def record(
    model: Model,
    service: Service,
    questions: Iterable[Question],
    arms: Sequence[str] = ("V1", "V6"),
    study_ciks: Iterable[int] = (),
) -> list[Request]:
    forbidden = set(study_ciks)
    out: list[Request] = []
    for q in questions:
        c = service.companies.resolve(q.company)
        if c is None or c.cik in forbidden:
            raise ValueError(f"{q.company}: the replay set uses development companies only")
        for arm in arms:
            rec = RecordingModel(model, c.ticker, arm, q.id)
            run_arm(arm, ArmContext(model=rec, service=service), q)
            for r in rec.requests:
                r.id = f"{q.id}-{arm}-{r.step}"
            out += rec.requests
    return out


def shape(requests: Sequence[Request], kind: str, rate: float = 1.0) -> list[Request]:
    """Order and arrival times for one shape; ``rate`` is requests per second."""
    if kind not in SHAPES:
        raise ValueError(kind)
    by_company: dict[str, list[Request]] = defaultdict(list)
    for r in requests:
        by_company[r.company].append(r)
    if kind == "repeated":
        company = max(sorted(by_company), key=lambda c: len(by_company[c]))
        order = list(by_company[company])
    else:
        queues = [list(by_company[c]) for c in sorted(by_company)]
        order = []
        while any(queues):
            for q in queues:
                if q:
                    order.append(q.pop(0))
    out = []
    for i, r in enumerate(order):
        arrival = 0.0 if kind == "burst" else i / rate
        out.append(Request(**{**asdict(r), "arrival": arrival}))
    return out


def length_bucket(r: Request, edges: Sequence[int] = (4000, 12000)) -> str:
    """Three prompt lengths for the capacity comparison."""
    if r.prompt_chars < edges[0]:
        return "short"
    return "medium" if r.prompt_chars < edges[1] else "long"


def write(requests: Iterable[Request], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for r in requests:
            fh.write(json.dumps(asdict(r)) + "\n")
            n += 1
    return n


def read(path: Path) -> list[Request]:
    return [Request(**json.loads(x)) for x in path.read_text().splitlines() if x.strip()]
