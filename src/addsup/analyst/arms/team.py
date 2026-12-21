"""V2 (three specialists and an aggregator) and V3 (V2 plus one debate round)."""

from __future__ import annotations

from typing import Any

from addsup.analyst.arms.base import ArmResult, Run, parse_or_none, prompt

AREAS = {
    "income": "revenue, operating income, net income and diluted earnings per share",
    "balance": (
        "total assets, total liabilities, shareholders' equity, cash, operating cash flow "
        "and shares outstanding"
    ),
    "derived": "revenue growth, net margin and operating margin",
}


def _specialists(run: Run) -> list[dict[str, Any]]:
    drafts: list[dict[str, Any]] = []
    for area, text in AREAS.items():
        a = run.agent(
            prompt("specialist", area=area, area_text=text),
            run.user(run.question.text()),
            name=f"specialist-{area}",
        )
        ans = parse_or_none(a.final)
        drafts.append(ans.model_dump() if ans else {"prose": a.final, "figures": []})
    return drafts


def _aggregate(run: Run, drafts: list[dict[str, Any]], **extra: Any) -> ArmResult:
    a = run.agent(
        prompt("aggregator"),
        run.user(run.question.text(), draft=drafts),
        tools=False,
        name="aggregator",
    )
    return run.finish(a, **extra)


def v2(run: Run) -> ArmResult:
    drafts = _specialists(run)
    return _aggregate(run, drafts, n_drafts=len(drafts))


def v3(run: Run) -> ArmResult:
    drafts = _specialists(run)
    revised: list[dict[str, Any]] = []
    for area in AREAS:
        a = run.agent(
            prompt("debater", area=area),
            run.user(run.question.text(), draft=drafts),
            name=f"debater-{area}",
        )
        ans = parse_or_none(a.final)
        if ans is not None:
            revised.append(ans.model_dump())
    return _aggregate(run, revised or drafts, n_drafts=len(drafts), debate_drafts=len(revised))
