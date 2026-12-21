"""Derived values: growth between two periods and margins (docs/DESIGN.md, "Derived").

Growth is (a - b) / |b|; a margin is a / revenue; both operands must resolve, and both must
resolve on one basis: operands from two bases give ``contradicted`` / ``mixed_basis``.
Values are compared in percent with the percentage tolerance.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import TYPE_CHECKING

from addsup.facts.concepts import DERIVED, METRICS
from addsup.facts.periods import PeriodSpec, parse_period
from addsup.verify.claims import BasisRequest, Claim, ClaimUnit, Kind, Reason, Status, Verdict
from addsup.verify.resolve import Candidate, Expr, Resolver, candidates
from addsup.verify.tolerance import percent_matches, percent_tolerance

if TYPE_CHECKING:
    from addsup.verify.match import Checker

HUNDRED = Decimal(100)


def growth_expr(a: Expr, b: Expr, metric: str, period: str) -> Expr:
    n = len(a.histories)

    def fn(vals: Sequence[Decimal]) -> Decimal | None:
        x, y = a.fn(vals[:n]), b.fn(vals[n:])
        if x is None or y is None or y == 0:
            return None
        return (x - y) / abs(y) * HUNDRED

    return Expr(a.histories + b.histories, fn, "growth", metric, period)


def ratio_expr(a: Expr, b: Expr, metric: str, period: str) -> Expr:
    n = len(a.histories)

    def fn(vals: Sequence[Decimal]) -> Decimal | None:
        x, y = a.fn(vals[:n]), b.fn(vals[n:])
        if x is None or y is None or y == 0:
            return None
        return x / y * HUNDRED

    return Expr(a.histories + b.histories, fn, "margin", metric, period)


def check_derived(
    checker: Checker,
    claim: Claim,
    spec: PeriodSpec,
    resolver: Resolver,
    want: BasisRequest | None,
) -> Verdict:
    from addsup.verify.match import _nc, main_ref, pick, refs_of

    if claim.unit not in (ClaimUnit.PERCENT,):
        return _nc(claim, Reason.UNIT_MISMATCH, note="growth and margins are percentages")
    derived = DERIVED.get(claim.metric)
    if derived is not None and derived.denominator is not None:
        num, den = METRICS[derived.numerator], METRICS[derived.denominator]
        a, b = resolver.operand(num, spec), resolver.operand(den, spec)
        if a is None or b is None:
            return _missing(checker, claim, resolver)
        expr = ratio_expr(a, b, claim.metric, spec.label)
    else:
        name = derived.numerator if derived is not None else claim.metric
        metric = METRICS.get(name)
        if metric is None or (derived is None and claim.kind is not Kind.CHANGE_PCT):
            return _nc(claim, Reason.UNKNOWN_METRIC)
        try:
            prior = parse_period(claim.compare_period) if claim.compare_period else spec.prior()
        except ValueError:
            return _nc(claim, Reason.BAD_PERIOD)
        a, b = resolver.operand(metric, spec), resolver.operand(metric, prior)
        if a is None or b is None:
            return _missing(checker, claim, resolver)
        expr = growth_expr(a, b, claim.metric, f"{spec.label} vs {prior.label}")
    consistent, mixed = candidates(expr)
    if not consistent:
        return _nc(claim, Reason.SUSPECT_FACT, note="an operand has only suspect values")
    written = claim.written

    def ok(c: Candidate) -> bool:
        return percent_matches(claim.value, written, c.value)

    matches = [c for c in consistent if ok(c)]
    hit, target = pick(consistent, matches, want)
    tol = percent_tolerance(written)
    if hit is not None:
        return Verdict(
            claim=claim,
            status=Status.VERIFIED,
            reason=Reason.MATCH,
            basis=hit.basis.value if hit.basis else None,
            fact=main_ref(hit, expr),
            operands=refs_of(hit, expr),
            expected=_round(hit.value),
            tolerance=tol,
        )
    base = Verdict(
        claim=claim,
        status=Status.CONTRADICTED,
        reason=Reason.VALUE_MISMATCH,
        fact=main_ref(target, expr),
        basis=target.basis.value if target.basis else None,
        expected=_round(target.value),
        tolerance=tol,
        operands=refs_of(target, expr),
    )
    if want is not None and matches:
        return base.model_copy(
            update={"reason": Reason.WRONG_BASIS, "other_fact": main_ref(matches[-1], expr)}
        )
    mixed_hits = [c for c in mixed if ok(c)]
    if mixed_hits:
        return base.model_copy(
            update={"reason": Reason.MIXED_BASIS, "operands": refs_of(mixed_hits[0], expr)}
        )
    return base


def _missing(checker: Checker, claim: Claim, resolver: Resolver) -> Verdict:
    from addsup.verify.match import _nc

    if resolver.as_of is not None:
        return _nc(claim, Reason.NOT_YET_FILED, note="an operand is not visible at the as-of time")
    return _nc(claim, Reason.OPERAND_MISSING)


def _round(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.0001"))
