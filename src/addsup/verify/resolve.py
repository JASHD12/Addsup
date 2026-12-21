"""Resolve a metric and a fiscal period to filed facts, with every basis they allow.

An *expression* is a function of one or more fact histories: a level read directly, a
fourth quarter as the year minus nine months, a growth rate, a margin. Its *consistent*
candidates are the values it took at each moment a new version became public (the operands
as one reader would have seen them at that moment); the first is ``first_reported``, the
last ``restated``, and a single one ``only_version``. Every other combination of operand
versions is *mixed*: operands from two bases.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from addsup.facts.concepts import ALL_TAGS, METRICS, Metric, Shape, metric_for_tag
from addsup.facts.model import FactRow
from addsup.facts.periods import (
    FiscalCalendar,
    PeriodSpec,
    is_annual,
    is_quarter,
    row_in_period,
    row_is_nine_months,
)
from addsup.facts.sec import FactStore
from addsup.facts.versions import Basis, History, Version, build_history, histories
from addsup.verify.claims import FactRef

COVER_WINDOW_DAYS = 100


@dataclass(frozen=True)
class Expr:
    histories: tuple[History, ...]
    fn: Callable[[Sequence[Decimal]], Decimal | None]
    how: str  # "direct", "q4_from_year_minus_nine_months", "growth", "margin"
    metric: str
    period: str


@dataclass(frozen=True)
class Candidate:
    value: Decimal
    basis: Basis | None  # None: mixed
    versions: tuple[Version, ...]


def candidates(expr: Expr) -> tuple[list[Candidate], list[Candidate]]:
    """Consistent and mixed candidates of an expression (suspect versions left out)."""
    usable = [h.usable for h in expr.histories]
    if any(not u for u in usable):
        return [], []
    times = sorted({v.accepted for u in usable for v in u})
    combos: list[tuple[Version, ...]] = []
    for t in times:
        pick: list[Version] = []
        for u in usable:
            seen = [v for v in u if v.accepted <= t]
            if not seen:
                break
            pick.append(seen[-1])
        else:
            combo = tuple(pick)
            if not combos or combos[-1] != combo:
                combos.append(combo)
    consistent: list[Candidate] = []
    for i, combo in enumerate(combos):
        if len(combos) == 1:
            basis = Basis.ONLY_VERSION
        elif i == 0:
            basis = Basis.FIRST_REPORTED
        else:
            basis = Basis.RESTATED
        value = expr.fn([v.value for v in combo])
        if value is not None:
            consistent.append(Candidate(value, basis, combo))
    seen_combos = set(combos)
    mixed: list[Candidate] = []
    for combo in itertools.product(*usable):
        if combo in seen_combos:
            continue
        value = expr.fn([v.value for v in combo])
        if value is not None:
            mixed.append(Candidate(value, None, tuple(combo)))
    return consistent, mixed


def suspect_values(expr: Expr) -> list[Decimal]:
    if len(expr.histories) != 1:
        return []
    return [v.value for v in expr.histories[0].versions if v.suspect]


def _identity(vals: Sequence[Decimal]) -> Decimal | None:
    return vals[0]


def _difference(vals: Sequence[Decimal]) -> Decimal | None:
    return vals[0] - vals[1]


class Resolver:
    """Facts of one company as visible at one as-of time."""

    def __init__(self, store: FactStore, cik: int, as_of: datetime | None):
        self.cik = cik
        self.as_of = as_of
        self.rows = store.facts(cik, None, as_of)
        self.cal = FiscalCalendar.from_rows(self.rows)
        self._by_tag: dict[str, list[FactRow]] = {}
        for r in self.rows:
            self._by_tag.setdefault(r.tag, []).append(r)

    def _rows_for(self, metric: Metric, tag: str, spec: PeriodSpec) -> list[FactRow]:
        rows = [r for r in self._by_tag.get(tag, []) if r.unit == metric.unit.value]
        instant = metric.shape is Shape.INSTANT
        direct = [r for r in rows if row_in_period(r, spec, self.cal, instant)]
        if direct or not instant:
            return direct
        # Cover-page counts (dei) are dated after the period end: accept them from the
        # report of that period when no balance-sheet value exists.
        end = self.period_end(spec)
        if end is None:
            return []
        want_form = "10-K" if spec.quarter is None else "10-Q"
        return [
            r
            for r in rows
            if r.taxonomy == "dei"
            and r.start is None
            and r.form.startswith(want_form)
            and end < r.end <= end + timedelta(days=COVER_WINDOW_DAYS)
        ]

    def period_end(self, spec: PeriodSpec) -> date | None:
        year_end = self.cal.year_end(spec.fy)
        if spec.quarter is None or spec.quarter == 4:
            return year_end
        start = self.cal.year_start(spec.fy)
        if start is None:
            return None
        return start + timedelta(days=round(91.3 * spec.quarter) - 1)

    def history(self, metric: Metric, spec: PeriodSpec) -> History | None:
        for tag in metric.tags:
            rows = self._rows_for(metric, tag, spec)
            if rows:
                return build_history(rows)
        return None

    def operand(self, metric: Metric, spec: PeriodSpec) -> Expr | None:
        hist = self.history(metric, spec)
        if hist is not None:
            return Expr((hist,), _identity, "direct", metric.name, spec.label)
        if spec.quarter == 4 and metric.additive and metric.shape is Shape.FLOW:
            year = PeriodSpec(spec.fy)
            for tag in metric.tags:
                rows = [r for r in self._by_tag.get(tag, []) if r.unit == metric.unit.value]
                annual = [r for r in rows if row_in_period(r, year, self.cal, False)]
                nine = [r for r in rows if row_is_nine_months(r, spec.fy, self.cal)]
                if annual and nine:
                    return Expr(
                        (build_history(annual), build_history(nine)),
                        _difference,
                        "q4_from_year_minus_nine_months",
                        metric.name,
                        spec.label,
                    )
        return None

    def label_period(self, row: FactRow) -> str | None:
        """A fiscal label for a row's period (FY2024, Q3 FY2025), or None."""
        fy = self.cal.fy_of_row(row)
        if row.start is None:
            year_end = self.cal.year_end(fy)
            if year_end is not None and abs((year_end - row.end).days) <= 3:
                return f"FY{fy}"
            q = self.cal.quarter_of(row.end, fy)
            return f"Q{q} FY{fy}" if q else None
        if is_annual(row.days):
            return f"FY{self.cal.label_for_end(row.end)}"
        if is_quarter(row.days):
            q = self.cal.quarter_of(row.end, fy)
            return f"Q{q} FY{fy}" if q else None
        return None

    def all_histories(self) -> list[tuple[Metric, str, History]]:
        """Every history among the ten metrics' tags, with metric and period label."""
        out: list[tuple[Metric, str, History]] = []
        rows = [r for r in self.rows if r.tag in ALL_TAGS]
        for hist in histories(rows).values():
            metric = metric_for_tag(hist.tag)
            if metric is None or hist.unit != metric.unit.value:
                continue
            label = self.label_period(hist.versions[0].first)
            if label is not None:
                out.append((metric, label, hist))
        return out


def fact_ref(
    row: FactRow,
    metric: str | None = None,
    period: str | None = None,
    basis: str | None = None,
    value: Decimal | None = None,
) -> FactRef:
    return FactRef(
        cik=row.cik,
        tag=row.tag,
        unit=row.unit,
        start=row.start.isoformat() if row.start else None,
        end=row.end.isoformat(),
        value=row.val if value is None else value,
        accn=row.accn,
        form=row.form,
        filed=row.filed.isoformat(),
        accepted=row.accepted.isoformat() if row.accepted else None,
        url=row.filing_url,
        metric=metric,
        period=period,
        basis=basis,
    )


def metric_named(name: str) -> Metric | None:
    return METRICS.get(name)
