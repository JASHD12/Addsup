"""V0 (no model), V1 (one agent with all tools) and V1T (V1 with thinking, same cap)."""

from __future__ import annotations

from decimal import Decimal

from addsup.analyst.answer import Answer, Figure
from addsup.analyst.arms.base import ArmResult, Run, prompt
from addsup.analyst.render import format_value, sentence
from addsup.facts.concepts import DERIVED, METRICS
from addsup.facts.periods import parse_period
from addsup.facts.versions import Basis
from addsup.verify.resolve import Resolver


def _level(res: Resolver, metric: str, period: str, basis: str | None) -> Decimal | None:
    hist = res.history(METRICS[metric], parse_period(period))
    if hist is None:
        return None
    usable = [v for v in hist.versions if not v.suspect] or hist.versions
    if basis == Basis.FIRST_REPORTED.value:
        return usable[0].value
    return usable[-1].value


def v0(run: Run) -> ArmResult:
    """A template filled from the facts: the numbers with no model at all. In no test."""
    q = run.question
    company = run.ctx.service.companies.resolve(q.company)
    if company is None:
        return run.result("no_answer", None, "unknown company")
    res = Resolver(run.ctx.service.store, company.cik, run.tools.as_of)
    figures: list[Figure] = []
    lines = [f"Figures for {company.ticker}, from its filings."]
    for req in q.required:
        if req.metric in METRICS:
            value = _level(res, req.metric, req.period, req.basis)
        else:
            d = DERIVED[req.metric]
            a = _level(res, d.numerator, req.period, req.basis)
            if d.denominator is None:
                b = _level(res, d.numerator, parse_period(req.period).prior().label, req.basis)
                value = None if a is None or not b else (a / b - 1) * 100
            else:
                b = _level(res, d.denominator, req.period, req.basis)
                value = None if a is None or not b else a / b * 100
        if value is None:
            lines.append(f"No filed value for {req.metric.replace('_', ' ')} in {req.period}.")
            continue
        digits, scale = format_value(value, req.metric)
        lines.append(sentence(req.metric, req.period, digits, scale, req.basis))
        figures.append(
            Figure(
                metric=req.metric,
                period=req.period,
                value=digits,
                scale=scale,
                basis=req.basis,
            )
        )
    return run.result("ok", Answer(prose=" ".join(lines), figures=figures))


def v1(run: Run) -> ArmResult:
    a = run.agent(prompt("analyst"), run.user(run.question.text()), name="analyst")
    return run.finish(a)


def v1t(run: Run) -> ArmResult:
    if not run.ctx.thinking_available:
        return run.result("dropped", None, "the model has no thinking switch")
    a = run.agent(
        prompt("analyst"),
        run.user(run.question.text()),
        run.params(thinking=True),
        name="analyst-thinking",
    )
    return run.finish(a, thinking=True)
