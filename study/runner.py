"""``addsup study run``: run arms on questions, score them with the checker, write records.

    uv run addsup study run --dev --model fake
    uv run addsup study run --dev --model openai:http://localhost:8000/v1:<model>@<rev>

A run writes one record (kind ``study1``, or ``study1-fake`` for the fake model) with every
answer's score and result, the prompts' hashes and the run's settings, and a JSONL trace
file whose SHA-256 is in the record. Runs with the fake model go to ``data/dryrun/records``
unless ``--records`` says otherwise: they test the code and measure nothing.

Restartable: answers already in ``<records>/partial/<run_id>.jsonl`` are not run again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from addsup.analyst.arms import ARMS, ArmContext, run_arm
from addsup.analyst.arms.base import prompt_hashes
from addsup.analyst.budget import CachedModel
from addsup.analyst.fake import FakeModel
from addsup.analyst.gateway import Model, OpenAICompatible
from addsup.analyst.question import Question
from addsup.analyst.score import score
from addsup.records import write_record
from addsup.service import Service
from study.tasks import load_questions


def make_model(spec: str) -> Model:
    if spec == "fake" or spec.startswith("fake:"):
        rate = float(spec.split(":", 1)[1]) if ":" in spec else 0.15
        return FakeModel(error_rate=rate)
    if spec.startswith("openai:"):
        rest = spec[len("openai:") :]
        base, _, model = rest.rpartition(":")
        name, _, rev = model.partition("@")
        if not base or not name:
            raise ValueError("use openai:<base_url>:<model>[@revision]")
        key = os.environ.get("ADDSUP_API_KEY", "none")  # hosted replication only (T311)
        return OpenAICompatible(base_url=base, model=name, revision=rev, api_key=key)
    raise ValueError(f"unknown model spec {spec!r}")


def run_id(settings: dict[str, Any]) -> str:
    blob = json.dumps(settings, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def repeats(questions: Sequence[Question], share: float, seed: int) -> set[str]:
    """The items run twice (temperature 0 except VS): a seeded share of the questions."""
    ids = sorted(q.id for q in questions)
    k = round(len(ids) * share)
    return set(random.Random(seed).sample(ids, k)) if k else set()


def run(
    service: Service,
    model: Model,
    questions: Sequence[Question],
    arms: Sequence[str],
    records: Path,
    cap: int = 12_000,
    seed: int = 0,
    votes: int = 5,
    repeat_share: float = 0.0,
    kind: str = "study1",
    settings_extra: dict[str, Any] | None = None,
) -> Path:
    settings = {
        "model": model.name,
        "arms": list(arms),
        "questions": [q.id for q in questions],
        "cap": cap,
        "seed": seed,
        "votes": votes,
        "repeat_share": repeat_share,
        "snapshot": service.snapshot,
        "prompts": prompt_hashes(),
        **(settings_extra or {}),
    }
    rid = run_id(settings)
    partial = records / "partial" / f"{rid}.jsonl"
    partial.parent.mkdir(parents=True, exist_ok=True)
    done: dict[tuple[str, str, int], dict[str, Any]] = {}
    if partial.exists():
        for line in partial.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                done[(row["arm"], row["question_id"], row["repeat"])] = row
    traces = records / "traces" / f"{rid}.jsonl"
    traces.parent.mkdir(parents=True, exist_ok=True)
    twice = repeats(questions, repeat_share, seed)
    ctx = ArmContext(model=model, service=service, cap=cap, seed=seed, votes=votes)
    for q in questions:
        for arm in arms:
            for rep in range(2 if q.id in twice else 1):
                if (arm, q.id, rep) in done:
                    continue
                result = run_arm(arm, ctx if rep == 0 else _rerun(ctx, rep), q)
                s, verdicts = score(service, q, result)
                row = {
                    "arm": arm,
                    "question_id": q.id,
                    "company": q.company,
                    "template": q.template,
                    "repeat": rep,
                    "score": s.model_dump(),
                    "result": result.to_dict(),
                    "verdicts": [v.model_dump(mode="json") for v in verdicts],
                }
                with traces.open("a", encoding="utf-8") as fh:
                    for span in result.trace:
                        fh.write(json.dumps(span, default=str) + "\n")
                with partial.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(row, default=str) + "\n")
                done[(arm, q.id, rep)] = row
    rows = sorted(done.values(), key=lambda r: (r["question_id"], r["arm"], r["repeat"]))
    trace_hash = hashlib.sha256(traces.read_bytes()).hexdigest() if traces.exists() else None
    return write_record(
        records,
        kind,
        {"run_id": rid, "answers": rows, "summary": summarise(rows)},
        inputs={**settings, "trace_file": traces.as_posix(), "trace_sha256": trace_hash},
    )


def _rerun(ctx: ArmContext, rep: int) -> ArmContext:
    from dataclasses import replace

    return replace(ctx, seed=ctx.seed + 7919 * rep)


def summarise(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Per arm: answers, mean contradicted share over answers with a checkable claim, and
    the guards. Descriptive only; the registered analysis is ``study/analyse.py``."""
    out: dict[str, Any] = {}
    for arm in sorted({r["arm"] for r in rows}):
        sc = [r["score"] for r in rows if r["arm"] == arm and r["repeat"] == 0]
        shares = [s["contradicted_share"] for s in sc if s["contradicted_share"] is not None]
        out[arm] = {
            "answers": len(sc),
            "ok": sum(s["status"] == "ok" for s in sc),
            "over_cap": sum(s["status"] == "over_cap" for s in sc),
            "mean_contradicted_share": sum(shares) / len(shares) if shares else None,
            "required_verified": sum(s["required_verified"] for s in sc),
            "required": sum(s["required"] for s in sc),
            "unlisted": sum(s["unlisted"] for s in sc),
            "tokens": sum(s["tokens"] for s in sc),
        }
    return out


def run_from_cli(args: argparse.Namespace) -> int:
    model = make_model(args.model)
    fake = isinstance(model, FakeModel)
    if args.cache is not None:
        model = CachedModel(model, args.cache)
    records = args.records or Path("data/dryrun/records" if fake else "study/records")
    arms = list(ARMS) if args.arms == "all" else [a.strip() for a in args.arms.split(",")]
    unknown = [a for a in arms if a not in ARMS]
    if unknown:
        print(f"unknown arms: {', '.join(unknown)}")
        return 2
    service = Service.load(args.snapshot)
    questions = load_questions(str(args.questions) if args.questions else None, args.dev)
    if args.limit:
        questions = questions[: args.limit]
    path = run(
        service,
        model,
        questions,
        arms,
        records,
        cap=args.cap,
        seed=args.seed,
        votes=args.votes,
        repeat_share=args.repeat_share,
        kind="study1-fake" if fake else "study1",
        settings_extra={"dev": bool(args.dev)},
    )
    data = json.loads(path.read_text())["data"]
    for arm, s in data["summary"].items():
        share = s["mean_contradicted_share"]
        share_text = "n/a" if share is None else f"{share:.3f}"
        print(
            f"{arm:4} answers {s['answers']:3}  ok {s['ok']:3}  contradicted share "
            f"{share_text}  required verified {s['required_verified']}/{s['required']}  "
            f"tokens {s['tokens']}"
        )
    print(f"record: {path}")
    if fake:
        print("fake model: this run tests the code and measures nothing about any model")
    return 0
