"""Which tag a metric resolves to, per company and fiscal year (T102), and the last complete
fiscal year of a company. Used by scripts/coverage.py and the company selection (T005)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from addsup.facts.concepts import METRICS
from addsup.facts.periods import FiscalCalendar, PeriodSpec
from addsup.facts.sec import FactStore
from addsup.verify.resolve import Resolver


def last_complete_year(store: FactStore, cik: int, as_of: datetime | None) -> int | None:
    rows = [r for r in store.facts(cik, None, as_of) if r.form.startswith("10-K")]
    cal = FiscalCalendar.from_rows(rows)
    return max(cal.year_ends) if cal.year_ends else None


@dataclass
class CompanyCoverage:
    cik: int
    last_year: int | None
    tags: dict[str, dict[int, str | None]] = field(default_factory=dict)

    def complete(self, years: int = 3) -> bool:
        if self.last_year is None:
            return False
        wanted = range(self.last_year - years + 1, self.last_year + 1)
        return all(self.tags.get(m, {}).get(y) for m in METRICS for y in wanted)

    def missing(self, years: int = 3) -> list[str]:
        if self.last_year is None:
            return ["no 10-K"]
        wanted = range(self.last_year - years + 1, self.last_year + 1)
        return [f"{m} FY{y}" for m in METRICS for y in wanted if not self.tags.get(m, {}).get(y)]


def company_coverage(
    store: FactStore, cik: int, as_of: datetime | None = None, years: int = 3
) -> CompanyCoverage:
    last = last_complete_year(store, cik, as_of)
    cov = CompanyCoverage(cik, last)
    if last is None:
        return cov
    resolver = Resolver(store, cik, as_of)
    for name, metric in METRICS.items():
        cov.tags[name] = {}
        for fy in range(last - years + 1, last + 1):
            hist = resolver.history(metric, PeriodSpec(fy))
            cov.tags[name][fy] = hist.tag if hist is not None else None
    return cov


def revenue_of(store: FactStore, cik: int, fy: int, as_of: datetime | None) -> float | None:
    hist = Resolver(store, cik, as_of).history(METRICS["revenue"], PeriodSpec(fy))
    if hist is None or not hist.usable:
        return None
    return float(hist.usable[-1].value)


def tag_wins(coverages: list[CompanyCoverage]) -> dict[str, Counter[str]]:
    out: dict[str, Counter[str]] = {m: Counter() for m in METRICS}
    for cov in coverages:
        for m, by_year in cov.tags.items():
            for tag in by_year.values():
                out[m][tag or "(none)"] += 1
    return out
