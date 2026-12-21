"""V4 (a fresh-context review without a checker), V5 (the checker's report, one revision
only if it flags something) and V5P (the same with the verdicts shuffled: placebo)."""

from __future__ import annotations

import random
from typing import Any

from addsup.analyst.answer import Answer
from addsup.analyst.arms.base import ArmResult, Run, prompt
from addsup.verify.claims import Verdict
from addsup.verify.extract import from_figures
from addsup.verify.match import Checker


def v4(run: Run) -> ArmResult:
    first = run.agent(prompt("analyst"), run.user(run.question.text()), name="analyst")
    draft = run.finish(first)
    if draft.answer is None:
        return draft
    review = run.agent(
        prompt("reviewer"),
        run.user(run.question.text(), draft=draft.answer.model_dump()),
        name="reviewer",
    )
    out = run.finish(review, draft=draft.answer.model_dump())
    return (
        out
        if out.answer is not None
        else run.result("ok", draft.answer, draft.raw, review="unparsed")
    )


def check_answer(run: Run, answer: Answer) -> list[Verdict]:
    q = run.question
    figs = [f.model_dump() for f in answer.figures]
    try:
        claims = from_figures(figs, q.company, q.period)
    except (KeyError, ValueError, ArithmeticError):
        claims = []
    checker = Checker(run.ctx.service.store, run.ctx.service.companies)
    with run.tracer.span("check addsup", addsup__claims=len(claims)):
        return checker.check_all(claims, run.tools.as_of)


def report_rows(verdicts: list[Verdict]) -> list[dict[str, Any]]:
    return [
        {
            "metric": v.claim.metric,
            "period": v.claim.period,
            "value": v.claim.written,
            "status": v.status.value,
            "reason": v.reason.value,
            "expected": None if v.expected is None else str(v.expected),
            "basis": v.basis,
        }
        for v in verdicts
    ]


def shuffle_verdicts(rows: list[dict[str, Any]], seed: int) -> list[dict[str, Any]]:
    """Each claim keeps its own metric, period and value but gets another claim's verdict
    (a derangement when there are two or more claims)."""
    if len(rows) < 2:
        return rows
    rng = random.Random(seed)
    idx = list(range(len(rows)))
    while True:
        rng.shuffle(idx)
        if all(i != j for i, j in enumerate(idx)):
            break
    keys = ("status", "reason", "expected", "basis")
    return [{**r, **{k: rows[j][k] for k in keys}} for r, j in zip(rows, idx, strict=True)]


def _v5(run: Run, placebo: bool) -> ArmResult:
    first = run.agent(prompt("analyst"), run.user(run.question.text()), name="analyst")
    draft = run.finish(first)
    if draft.answer is None:
        return draft
    rows = report_rows(check_answer(run, draft.answer))
    if placebo:
        rows = shuffle_verdicts(rows, run.ctx.seed + len(run.question.id))
    flagged = sum(r["status"] == "contradicted" for r in rows)
    info = {"draft": draft.answer.model_dump(), "report": rows, "flagged": flagged}
    if not flagged:
        return run.result("ok", draft.answer, draft.raw, revised=False, **info)
    rev = run.agent(
        prompt("reviser"),
        run.user(run.question.text(), draft=draft.answer.model_dump(), report=[rows]),
        tools=False,
        name="reviser",
    )
    out = run.finish(rev, revised=True, **info)
    return (
        out
        if out.answer is not None
        else run.result("ok", draft.answer, draft.raw, revised=False, **info)
    )


def v5(run: Run) -> ArmResult:
    return _v5(run, placebo=False)


def v5p(run: Run) -> ArmResult:
    return _v5(run, placebo=True)
