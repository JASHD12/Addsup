"""Fiscal periods: what "FY2024" or "Q3 FY2024" means for one company.

Rules (docs/DESIGN.md, "Matching rules"): annual facts last 350 to 380 days, quarterly 80 to
100; balance-sheet items are instants. Fiscal years resolve by the company's own year end:
the label of a fiscal year is learned from the company's own 10-K filings (the ``fy`` field
of a 10-K describes that filing, so the annual period that ends last in a 10-K carries the
filing's ``fy``). Without a 10-K, a year is labelled by the calendar year in which it ends,
except that a year ending in the first seven days of January belongs to the year before
(52/53-week calendars).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from addsup.facts.model import FactRow

ANNUAL_DAYS = (350, 380)
QUARTER_DAYS = (80, 100)
NINE_MONTH_DAYS = (260, 290)
END_SLACK_DAYS = 3


def is_annual(days: int) -> bool:
    return ANNUAL_DAYS[0] <= days <= ANNUAL_DAYS[1]


def is_quarter(days: int) -> bool:
    return QUARTER_DAYS[0] <= days <= QUARTER_DAYS[1]


def is_nine_months(days: int) -> bool:
    return NINE_MONTH_DAYS[0] <= days <= NINE_MONTH_DAYS[1]


@dataclass(frozen=True, order=True)
class PeriodSpec:
    """A fiscal period as a text names it: a fiscal year, optionally one quarter."""

    fy: int
    quarter: int | None = None

    @property
    def label(self) -> str:
        return f"FY{self.fy}" if self.quarter is None else f"Q{self.quarter} FY{self.fy}"

    def prior(self) -> PeriodSpec:
        """The comparable period one year earlier."""
        return PeriodSpec(self.fy - 1, self.quarter)

    def __str__(self) -> str:
        return self.label


_SPEC = re.compile(
    r"^\s*(?:(?:Q(?P<q1>[1-4])\s*(?:FY|fiscal\s*(?:year)?)?\s*'?(?P<y1>\d{2,4}))"
    r"|(?:(?:FY|fiscal\s*(?:year)?)\s*'?(?P<y2>\d{2,4})\s*(?:Q(?P<q2>[1-4]))?)"
    r"|(?:(?P<y3>\d{4})))\s*$",
    re.IGNORECASE,
)


def parse_period(text: str) -> PeriodSpec:
    """Parse ``FY2024``, ``fiscal 2024``, ``Q3 FY2024``, ``FY24 Q3`` or ``2024``."""
    m = _SPEC.match(text)
    if not m:
        raise ValueError(f"not a fiscal period: {text!r}")
    year_text = m.group("y1") or m.group("y2") or m.group("y3")
    year = int(year_text)
    if year < 100:
        year += 2000
    q = m.group("q1") or m.group("q2")
    return PeriodSpec(year, int(q) if q else None)


def heuristic_label(end: date) -> int:
    if end.month == 1 and end.day <= 7:
        return end.year - 1
    return end.year


class FiscalCalendar:
    """A company's fiscal year ends, by label, learned from its 10-K filings."""

    def __init__(self, year_ends: dict[int, date] | None = None):
        self.year_ends: dict[int, date] = dict(year_ends or {})

    @classmethod
    def from_rows(cls, rows: Iterable[FactRow]) -> FiscalCalendar:
        latest_end: dict[str, tuple[date, int | None]] = {}
        for r in rows:
            if r.form not in ("10-K", "10-K/A", "10-KT") or r.start is None:
                continue
            if not is_annual(r.days):
                continue
            prev = latest_end.get(r.accn)
            if prev is None or r.end > prev[0]:
                latest_end[r.accn] = (r.end, r.fy)
        year_ends: dict[int, date] = {}
        for end, fy in latest_end.values():
            if fy is not None:
                # An amendment may repeat a label; keep the end seen most recently filed
                # only if it agrees, otherwise keep the first (the original 10-K).
                year_ends.setdefault(int(fy), end)
        return cls(year_ends)

    def label_for_end(self, end: date) -> int:
        for label, known in self.year_ends.items():
            if abs((known - end).days) <= END_SLACK_DAYS:
                return label
        return heuristic_label(end)

    def year_end(self, fy: int) -> date | None:
        return self.year_ends.get(fy)

    def year_start(self, fy: int) -> date | None:
        prev = self.year_ends.get(fy - 1)
        if prev is not None:
            return prev + timedelta(days=1)
        end = self.year_ends.get(fy)
        if end is not None:
            return end - timedelta(days=364)
        return None

    def quarter_of(self, end: date, fy: int) -> int | None:
        """Which quarter of fiscal year ``fy`` ends at ``end`` (None if not inside it)."""
        start = self.year_start(fy)
        year_end = self.year_end(fy)
        if start is None or year_end is None:
            return None
        if not (start < end <= year_end + timedelta(days=END_SLACK_DAYS)):
            return None
        q = round((end - start).days / 91.3)
        return min(max(q, 1), 4)

    def fy_of_row(self, row: FactRow) -> int:
        """The fiscal year a row's period belongs to (by its end date)."""
        for label in sorted(self.year_ends):
            start = self.year_start(label)
            end = self.year_ends[label]
            if start is not None and start <= row.end <= end + timedelta(days=END_SLACK_DAYS):
                return label
        return heuristic_label(row.end)


def row_in_period(row: FactRow, spec: PeriodSpec, cal: FiscalCalendar, instant: bool) -> bool:
    """Does a fact row state the value of ``spec`` directly (no derivation)?"""
    if instant:
        if row.start is not None:
            return False
        if spec.quarter is None:
            return cal.label_for_end(row.end) == spec.fy and _is_year_end(row.end, spec.fy, cal)
        if cal.fy_of_row(row) != spec.fy:
            return False
        return cal.quarter_of(row.end, spec.fy) == spec.quarter and _near_quarter_end(
            row.end, spec, cal
        )
    if row.start is None:
        return False
    if spec.quarter is None:
        return is_annual(row.days) and cal.label_for_end(row.end) == spec.fy
    return (
        is_quarter(row.days)
        and cal.fy_of_row(row) == spec.fy
        and cal.quarter_of(row.end, spec.fy) == spec.quarter
    )


def row_is_nine_months(row: FactRow, fy: int, cal: FiscalCalendar) -> bool:
    return (
        row.start is not None
        and is_nine_months(row.days)
        and cal.fy_of_row(row) == fy
        and cal.quarter_of(row.end, fy) == 3
    )


def _is_year_end(end: date, fy: int, cal: FiscalCalendar) -> bool:
    known = cal.year_end(fy)
    if known is None:
        return True  # labelled by the heuristic already
    return abs((known - end).days) <= END_SLACK_DAYS


def _near_quarter_end(end: date, spec: PeriodSpec, cal: FiscalCalendar) -> bool:
    start = cal.year_start(spec.fy)
    if start is None or spec.quarter is None:
        return False
    expected = start + timedelta(days=round(91.3 * spec.quarter) - 1)
    return abs((expected - end).days) <= 10
