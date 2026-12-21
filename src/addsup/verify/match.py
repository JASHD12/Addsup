"""Match a claim against filed facts (docs/DESIGN.md, "Matching rules").

The checker reports and never rewrites a number.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal

from addsup.facts.concepts import DERIVED, METRICS, Metric
from addsup.facts.periods import PeriodSpec, parse_period
from addsup.facts.sec import FactStore
from addsup.facts.snapshot import CompanyIndex
from addsup.facts.versions import Basis
from addsup.verify import derive
from addsup.verify.claims import (
    BasisRequest,
    Claim,
    ClaimUnit,
    FactRef,
    Kind,
    Reason,
    Scale,
    Status,
    Verdict,
)
from addsup.verify.resolve import Candidate, Expr, Resolver, candidates, fact_ref, suspect_values
from addsup.verify.tolerance import level_matches, level_tolerance


class Checker:
    """The deterministic checker. It contains no trained part (rule 11)."""

    def __init__(self, store: FactStore, companies: CompanyIndex):
        self.store = store
        self.companies = companies

    def check_all(
        self,
        claims: Iterable[Claim],
        as_of: datetime | None = None,
        basis: BasisRequest | None = None,
    ) -> list[Verdict]:
        return [self.check(c, as_of=as_of, basis=basis) for c in claims]

    def check(
        self, claim: Claim, as_of: datetime | None = None, basis: BasisRequest | None = None
    ) -> Verdict:
        company = self.companies.resolve(claim.company)
        if company is None:
            return _nc(claim, Reason.UNKNOWN_COMPANY)
        try:
            spec = parse_period(claim.period)
        except ValueError:
            return _nc(claim, Reason.BAD_PERIOD)
        want = claim.basis or basis
        resolver = Resolver(self.store, company.cik, as_of)
        if claim.metric in DERIVED or claim.kind is not Kind.LEVEL:
            return derive.check_derived(self, claim, spec, resolver, want)
        metric = METRICS.get(claim.metric)
        if metric is None:
            return _nc(claim, Reason.UNKNOWN_METRIC)
        if claim.unit.value != metric.unit.value:
            return _nc(claim, Reason.UNIT_MISMATCH, note=f"{metric.name} is in {metric.unit.value}")
        expr = resolver.operand(metric, spec)
        if expr is None:
            return self.missing(claim, as_of)
        return judge_level(self, claim, expr, resolver, metric, spec, want)

    def missing(self, claim: Claim, as_of: datetime | None) -> Verdict:
        """No fact visible. With an as-of time the verdict says only that nothing was
        visible then; it never looks at filings after the as-of time."""
        if as_of is not None:
            return _nc(claim, Reason.NOT_YET_FILED, note="no fact visible at the as-of time")
        return _nc(claim, Reason.NO_FACT)


def _nc(claim: Claim, reason: Reason, note: str | None = None) -> Verdict:
    return Verdict(claim=claim, status=Status.NOT_CHECKABLE, reason=reason, note=note)


def refs_of(cand: Candidate, expr: Expr) -> list[FactRef]:
    basis = cand.basis.value if cand.basis else "mixed"
    return [
        fact_ref(v.first, metric=expr.metric, period=expr.period, basis=basis)
        for v in cand.versions
    ]


def main_ref(cand: Candidate, expr: Expr) -> FactRef:
    """One fact for the report: the row itself, or the derived value with the latest row."""
    basis = cand.basis.value if cand.basis else "mixed"
    if len(cand.versions) == 1:
        return fact_ref(cand.versions[0].first, expr.metric, expr.period, basis)
    newest = max((v.first for v in cand.versions), key=lambda r: r.visible_at)
    return fact_ref(newest, expr.metric, expr.period, basis, value=cand.value)


def pick(
    consistent: list[Candidate], matches: list[Candidate], want: BasisRequest | None
) -> tuple[Candidate | None, Candidate]:
    """Return (matching candidate or None, target candidate for the report)."""
    target = consistent[0] if want is BasisRequest.FIRST_REPORTED else consistent[-1]
    if want is not None:
        return (target if target in matches else None), target
    if matches:
        # Prefer the latest consistent value when several match (values within tolerance).
        return matches[-1], matches[-1]
    return None, target


def judge_level(
    checker: Checker,
    claim: Claim,
    expr: Expr,
    resolver: Resolver,
    metric: Metric,
    spec: PeriodSpec,
    want: BasisRequest | None,
) -> Verdict:
    consistent, mixed = candidates(expr)
    written = claim.written
    scale = claim.scale.factor
    if not consistent:
        return _nc(claim, Reason.SUSPECT_FACT, note="every filed version is suspect")

    def ok(c: Candidate) -> bool:
        return level_matches(claim.value, written, scale, c.value)

    matches = [c for c in consistent if ok(c)]
    hit, target = pick(consistent, matches, want)
    tol = level_tolerance(written, scale, target.value)
    if hit is not None:
        basis = hit.basis.value if hit.basis else None
        return Verdict(
            claim=claim,
            status=Status.VERIFIED,
            reason=Reason.MATCH,
            basis=basis,
            fact=main_ref(hit, expr),
            operands=refs_of(hit, expr) if len(hit.versions) > 1 else [],
            expected=hit.value,
            tolerance=tol,
        )
    base = Verdict(
        claim=claim,
        status=Status.CONTRADICTED,
        reason=Reason.VALUE_MISMATCH,
        fact=main_ref(target, expr),
        basis=target.basis.value if target.basis else None,
        expected=target.value,
        tolerance=tol,
    )
    if want is not None and matches:
        other = matches[-1]
        return base.model_copy(
            update={
                "reason": Reason.WRONG_BASIS,
                "other_fact": main_ref(other, expr),
                "note": f"matches the {other.basis.value if other.basis else 'mixed'} value",
            }
        )
    mixed_hits = [c for c in mixed if ok(c)]
    if mixed_hits:
        return base.model_copy(
            update={"reason": Reason.MIXED_BASIS, "operands": refs_of(mixed_hits[0], expr)}
        )
    if any(level_matches(claim.value, written, scale, v) for v in suspect_values(expr)):
        return _nc(claim, Reason.SUSPECT_FACT, note="matches a suspect filed value")
    other_fact = find_other_fact(claim, resolver, metric, spec, expr)
    if other_fact is not None:
        return base.model_copy(
            update={"reason": Reason.VALUE_OF_OTHER_FACT, "other_fact": other_fact}
        )
    return base


def find_other_fact(
    claim: Claim, resolver: Resolver, metric: Metric, spec: PeriodSpec, expr: Expr
) -> FactRef | None:
    """The fact of the same company, among the ten metrics, whose value the claim states:
    the right fact at another scale, the same metric in another period, another metric in
    the same period, or another metric in another period (in that order)."""
    written = claim.written
    own = {id(h) for h in expr.histories}
    # 1. The right fact at another scale.
    if len(expr.histories) == 1:
        for v in expr.histories[0].usable:
            for scale in Scale:
                if scale is claim.scale:
                    continue
                if level_matches(claim.value, written, scale.factor, v.value):
                    ref = fact_ref(
                        v.first, metric.name, spec.label, expr.histories[0].basis_of(v).value
                    )
                    return ref.model_copy(update={"period": f"{spec.label} (scale {scale.value})"})
    found: dict[int, FactRef] = {}
    for m, label, hist in resolver.all_histories():
        if hist.unit != metric.unit.value or id(hist) in own:
            continue
        same_metric = m.name == metric.name
        same_period = label == spec.label
        if same_metric and same_period:
            continue  # another tag for the same fact: not "another fact"
        rank = 2 if same_metric else (3 if same_period else 4)
        if rank in found:
            continue
        for v in hist.usable:
            if level_matches(claim.value, written, claim.scale.factor, v.value):
                found[rank] = fact_ref(v.first, m.name, label, hist.basis_of(v).value)
                break
    for rank in (2, 3, 4):
        if rank in found:
            return found[rank]
    return None


def basis_label(basis: Basis | None) -> str:
    return basis.value if basis else "mixed"


def as_percent(x: Decimal) -> Decimal:
    return x * 100


CLAIM_UNIT_FOR_METRIC = {m.name: ClaimUnit(m.unit.value) for m in METRICS.values()}
