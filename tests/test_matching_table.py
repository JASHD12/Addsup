"""T104: the matching rules as a table of cases (docs/DESIGN.md, "Matching rules").

Written before the bodies of versions.py, match.py, derive.py and tolerance.py; they are
the specification those bodies must meet. Companies are invented (tests/fixtures).

Fixture facts used below (USD unless noted):

EXMP, fiscal year ends late January. Revenue FY2022 16.0bn; FY2023 21.45bn, restated 20.9bn;
FY2024 27.83bn, restated 27.2bn; FY2025 33.12bn; quarters of FY2025: Q1 7.9bn, Q2 8.2bn,
Q3 8.4bn, nine months 24.5bn (so Q4 = 8.62bn). Operating income FY2023 4.1bn, FY2024 5.35bn,
FY2025 6.3bn. Net income FY2022 2.6bn, FY2023 3.25bn, FY2024 4.18bn, FY2025 5.0bn, Q3 FY2025
1.3bn, nine months 3.7bn. Diluted EPS FY2023 13.10 then 1.31 (ten-for-one split), FY2024
16.80 then 1.68, FY2025 2.01. Assets 52/61/70bn, liabilities 20/23.5/26bn, equity
32/37.5/44bn, operating cash flow 5.6/6.9/8.1bn, cash 9.8/11.2/13.4bn (FY2024 cash also filed
once as 11.2 million: suspect), shares 248m / 249m then 2.49bn (split) / 2.5bn.
SMPL, calendar year. Revenue (fallback tag) FY2023 4,812.3m, FY2024 5,104.7m; operating
income FY2024 1.15bn, FY2023 filed as +1bn and later -1bn (both suspect); net income 640m,
702m; EPS 3.21, 3.55; no total liabilities; shares 197.4m on the cover page only.
JANR, 53-week fiscal 2024 ending 4 January 2025. Revenue 2.25bn, 2.48bn; net income 90m,
101m.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import pytest

from addsup.facts.concepts import DERIVED, METRICS
from addsup.facts.model import parse_as_of
from addsup.facts.sec import FactStore
from addsup.facts.snapshot import CompanyIndex
from addsup.verify.claims import BasisRequest, Claim, ClaimUnit, Kind, Scale
from addsup.verify.match import Checker

SCALES = {"1": Scale.ONE, "K": Scale.THOUSAND, "M": Scale.MILLION, "B": Scale.BILLION}

V, X, N = "verified", "contradicted", "not_checkable"
FR, RS, OV = "first_reported", "restated", "only_version"


@dataclass(frozen=True)
class Case:
    id: str
    company: str
    metric: str
    period: str
    text: str
    scale: str = "1"
    status: str = V
    reason: str | None = None
    basis: str | None = None
    want: str | None = None  # basis fixed by the question or the text
    as_of: str | None = None
    unit: str | None = None
    kind: str | None = None
    compare: str | None = None

    def claim(self) -> Claim:
        if self.metric in METRICS:
            unit = ClaimUnit(self.unit or METRICS[self.metric].unit.value)
            kind = Kind(self.kind or "level")
        else:
            unit = ClaimUnit(self.unit or "percent")
            default = (
                "change_pct"
                if DERIVED.get(self.metric) and DERIVED[self.metric].denominator is None
                else "ratio"
            )
            kind = Kind(self.kind or default)
        return Claim(
            company=self.company,
            metric=self.metric,
            period=self.period,
            value=Decimal(self.text.replace(",", "")),
            value_text=self.text,
            scale=SCALES[self.scale],
            unit=unit,
            kind=kind,
            basis=BasisRequest(self.want) if self.want else None,
            compare_period=self.compare,
        )


def c(
    id: str,
    company: str,
    metric: str,
    period: str,
    text: str,
    scale: str = "1",
    status: str = V,
    reason: str | None = None,
    basis: str | None = None,
    **kw: Any,
) -> Case:
    if reason is None:
        reason = "match" if status == V else "value_mismatch"
    return Case(id, company, metric, period, text, scale, status, reason, basis, **kw)


CASES: list[Case] = [
    # --- rounding: a written value matches within half its last digit + 0.1% of the fact
    c("round-4sig", "EXMP", "revenue", "FY2025", "33.12", "B", basis=OV),
    c("round-3sig", "EXMP", "revenue", "FY2025", "33.1", "B", basis=OV),
    c("round-2sig", "EXMP", "revenue", "FY2025", "33", "B", basis=OV),
    c("round-5sig", "EXMP", "revenue", "FY2025", "33.120", "B", basis=OV),
    c("round-millions", "EXMP", "revenue", "FY2025", "33,120", "M", basis=OV),
    c("round-units", "EXMP", "revenue", "FY2025", "33120000000", basis=OV),
    c("round-in-relative-band", "EXMP", "revenue", "FY2025", "33.13", "B", basis=OV),
    c("round-just-outside", "EXMP", "revenue", "FY2025", "33.16", "B", X),
    c("round-far", "EXMP", "revenue", "FY2025", "33.3", "B", X),
    c("round-2sig-far", "EXMP", "revenue", "FY2025", "34", "B", X),
    c("round-millions-close", "EXMP", "revenue", "FY2025", "33,100", "M", basis=OV),
    c("round-millions-2sig", "EXMP", "revenue", "FY2025", "33,000", "M", basis=OV),
    c("round-millions-off", "EXMP", "revenue", "FY2025", "33,500", "M", X),
    c("round-trailing-zeros", "SMPL", "net_income", "FY2024", "700", "M", basis=OV),
    c("round-thousands", "EXMP", "revenue", "FY2025", "33,120,000", "K", basis=OV),
    c("round-eps-2dp", "EXMP", "eps_diluted", "FY2025", "2.01", basis=OV),
    c("round-eps-1dp", "EXMP", "eps_diluted", "FY2025", "2.0", basis=OV),
    c("round-eps-off-by-cent", "EXMP", "eps_diluted", "FY2025", "2.03", status=X),
    c("round-eps-3dp", "EXMP", "eps_diluted", "FY2025", "2.010", basis=OV),
    c("round-assets", "EXMP", "total_assets", "FY2025", "70", "B", basis=OV),
    c("round-assets-off", "EXMP", "total_assets", "FY2025", "71", "B", X),
    c("round-liabilities", "EXMP", "total_liabilities", "FY2024", "23.5", "B", basis=OV),
    c("round-liabilities-2sig", "EXMP", "total_liabilities", "FY2024", "24", "B", basis=OV),
    c("round-equity", "EXMP", "shareholders_equity", "FY2025", "44.0", "B", basis=OV),
    c("round-ocf", "EXMP", "operating_cash_flow", "FY2025", "8.1", "B", basis=OV),
    c("round-ocf-off", "EXMP", "operating_cash_flow", "FY2025", "8.3", "B", X),
    c("round-cash", "EXMP", "cash", "FY2025", "13.4", "B", basis=OV),
    c("round-smpl-rev", "SMPL", "revenue", "FY2024", "5.10", "B", basis=OV),
    c("round-smpl-rev-m", "SMPL", "revenue", "FY2024", "5,104.7", "M", basis=OV),
    c("round-smpl-rev-off", "SMPL", "revenue", "FY2024", "5,150", "M", X),
    c("round-smpl-ni", "SMPL", "net_income", "FY2024", "702", "M", basis=OV),
    c("round-smpl-ni-0.7", "SMPL", "net_income", "FY2024", "0.7", "B", basis=OV),
    # --- scale: the right digits at the wrong scale name the fact
    c(
        "scale-millions-for-billions",
        "EXMP",
        "revenue",
        "FY2025",
        "33.12",
        "M",
        X,
        "value_of_other_fact",
    ),
    c("scale-thousands", "EXMP", "net_income", "FY2025", "5,000", "K", X, "value_of_other_fact"),
    c(
        "scale-units-for-billions",
        "EXMP",
        "total_assets",
        "FY2025",
        "70",
        "1",
        X,
        "value_of_other_fact",
    ),
    c(
        "scale-billions-for-millions",
        "SMPL",
        "net_income",
        "FY2024",
        "702",
        "B",
        X,
        "value_of_other_fact",
    ),
    c("scale-right", "SMPL", "net_income", "FY2024", "702,000", "K", basis=OV),
    # --- fiscal year ends: the company's own labels
    c("fy-late-january", "EXMP", "revenue", "FY2025", "33.12", "B", basis=OV),
    c("fy-late-january-prior", "EXMP", "net_income", "FY2024", "4.18", "B", basis=OV),
    c("fy-53-week-early-january", "JANR", "revenue", "FY2024", "2.48", "B", basis=OV),
    c("fy-53-week-prior", "JANR", "revenue", "FY2023", "2.25", "B", basis=OV),
    c("fy-53-week-ni", "JANR", "net_income", "FY2024", "101", "M", basis=OV),
    c("fy-not-filed-ever", "JANR", "revenue", "FY2025", "2.6", "B", N, "no_fact"),
    c("fy-calendar", "SMPL", "eps_diluted", "FY2023", "3.21", basis=OV),
    c("fy-label-fiscal", "EXMP", "operating_income", "fiscal 2025", "6.3", "B", basis=OV),
    c("fy-label-short", "EXMP", "operating_income", "FY25", "6.3", "B", basis=OV),
    c("fy-oldest-comparative", "EXMP", "revenue", "FY2022", "16.0", "B", basis=OV),
    c("fy-2022-ni", "EXMP", "net_income", "FY2022", "2.6", "B", basis=OV),
    # --- quarters and the fourth quarter (year minus nine months, flows that add up only)
    c("q1", "EXMP", "revenue", "Q1 FY2025", "7.9", "B", basis=OV),
    c("q2", "EXMP", "revenue", "Q2 FY2025", "8.2", "B", basis=OV),
    c("q3", "EXMP", "revenue", "Q3 FY2025", "8.4", "B", basis=OV),
    c("q4-derived-revenue", "EXMP", "revenue", "Q4 FY2025", "8.62", "B", basis=OV),
    c("q4-derived-revenue-2sig", "EXMP", "revenue", "Q4 FY2025", "8.6", "B", basis=OV),
    c("q4-derived-wrong", "EXMP", "revenue", "Q4 FY2025", "8.9", "B", X),
    c("q4-derived-net-income", "EXMP", "net_income", "Q4 FY2025", "1.3", "B", basis=OV),
    c("q4-never-for-eps", "EXMP", "eps_diluted", "Q4 FY2025", "0.53", status=N, reason="no_fact"),
    c("q4-no-nine-months", "EXMP", "operating_income", "Q4 FY2025", "1.6", "B", N, "no_fact"),
    c("q1-prior-year", "EXMP", "revenue", "Q1 FY2024", "6.1", "B", basis=OV),
    c("q-wrong-quarter", "EXMP", "revenue", "Q2 FY2025", "8.4", "B", X, "value_of_other_fact"),
    c("q1-cash-instant", "EXMP", "cash", "Q1 FY2025", "12.0", "B", basis=OV),
    c("q3-net-income", "EXMP", "net_income", "Q3 FY2025", "1.3", "B", basis=OV),
    # --- restated values: two true values, the report names the basis
    c("restated-first", "EXMP", "revenue", "FY2024", "27.83", "B", basis=FR),
    c("restated-latest", "EXMP", "revenue", "FY2024", "27.2", "B", basis=RS),
    c("restated-first-2023", "EXMP", "revenue", "FY2023", "21.45", "B", basis=FR),
    c("restated-latest-2023", "EXMP", "revenue", "FY2023", "20.9", "B", basis=RS),
    c("restated-neither", "EXMP", "revenue", "FY2024", "27.5", "B", X),
    c("restated-want-first-ok", "EXMP", "revenue", "FY2024", "27.83", "B", basis=FR, want=FR),
    c("restated-want-latest-ok", "EXMP", "revenue", "FY2024", "27.2", "B", basis=RS, want=RS),
    c(
        "restated-want-latest-got-first",
        "EXMP",
        "revenue",
        "FY2024",
        "27.83",
        "B",
        X,
        "wrong_basis",
        basis=RS,
        want=RS,
    ),
    c(
        "restated-want-first-got-latest",
        "EXMP",
        "revenue",
        "FY2024",
        "27.2",
        "B",
        X,
        "wrong_basis",
        basis=FR,
        want=FR,
    ),
    c(
        "restated-want-first-2023",
        "EXMP",
        "revenue",
        "FY2023",
        "20.9",
        "B",
        X,
        "wrong_basis",
        basis=FR,
        want=FR,
    ),
    c("only-version-with-want", "EXMP", "revenue", "FY2025", "33.12", "B", basis=OV, want=FR),
    c(
        "unchanged-refiling-is-one-version",
        "EXMP",
        "operating_income",
        "FY2023",
        "4.1",
        "B",
        basis=OV,
    ),
    # --- splits: per-share values and share counts
    c("split-eps-first", "EXMP", "eps_diluted", "FY2024", "16.80", basis=FR),
    c("split-eps-adjusted", "EXMP", "eps_diluted", "FY2024", "1.68", basis=RS),
    c("split-eps-2023-first", "EXMP", "eps_diluted", "FY2023", "13.10", basis=FR),
    c("split-eps-2023-adjusted", "EXMP", "eps_diluted", "FY2023", "1.31", basis=RS),
    c(
        "split-eps-want-adjusted-got-first",
        "EXMP",
        "eps_diluted",
        "FY2024",
        "16.80",
        "1",
        X,
        "wrong_basis",
        basis=RS,
        want=RS,
    ),
    c("split-eps-wrong", "EXMP", "eps_diluted", "FY2024", "1.86", status=X),
    c("split-shares-first", "EXMP", "shares_outstanding", "FY2024", "249", "M", basis=FR),
    c("split-shares-adjusted", "EXMP", "shares_outstanding", "FY2024", "2.49", "B", basis=RS),
    c("split-shares-2025", "EXMP", "shares_outstanding", "FY2025", "2.5", "B", basis=OV),
    c("split-eps-q1-restated", "EXMP", "eps_diluted", "Q1 FY2025", "0.50", basis=RS),
    c("split-eps-q1-first", "EXMP", "eps_diluted", "Q1 FY2025", "4.95", basis=FR),
    # --- wrong period, wrong metric: value of another fact
    c("other-period-revenue", "EXMP", "revenue", "FY2025", "27.83", "B", X, "value_of_other_fact"),
    c(
        "other-metric-same-period",
        "EXMP",
        "net_income",
        "FY2024",
        "5.35",
        "B",
        X,
        "value_of_other_fact",
    ),
    c(
        "other-metric-other-period",
        "EXMP",
        "net_income",
        "FY2025",
        "6.9",
        "B",
        X,
        "value_of_other_fact",
    ),
    c("other-period-assets", "EXMP", "total_assets", "FY2025", "61", "B", X, "value_of_other_fact"),
    c(
        "other-period-eps",
        "EXMP",
        "eps_diluted",
        "FY2025",
        "1.68",
        status=X,
        reason="value_of_other_fact",
    ),
    c(
        "other-metric-equity-liab",
        "EXMP",
        "shareholders_equity",
        "FY2025",
        "26",
        "B",
        X,
        "value_of_other_fact",
    ),
    c("other-period-smpl", "SMPL", "net_income", "FY2024", "640", "M", X, "value_of_other_fact"),
    c("other-quarter-as-year", "EXMP", "revenue", "FY2025", "8.4", "B", X, "value_of_other_fact"),
    # --- sign
    c("sign-negative-income", "EXMP", "net_income", "FY2024", "-4.18", "B", X),
    c("sign-suspect-pair", "SMPL", "operating_income", "FY2023", "1", "B", N, "suspect_fact"),
    c("sign-suspect-pair-neg", "SMPL", "operating_income", "FY2023", "-1", "B", N, "suspect_fact"),
    c("sign-unaffected-year", "SMPL", "operating_income", "FY2024", "1.15", "B", basis=OV),
    # --- suspect values (factor 1,000) are never used to contradict
    c("suspect-cash-right", "EXMP", "cash", "FY2024", "11.2", "B", basis=OV),
    c("suspect-cash-matches-suspect", "EXMP", "cash", "FY2024", "11.2", "M", N, "suspect_fact"),
    c("suspect-cash-wrong", "EXMP", "cash", "FY2024", "10.5", "B", X),
    # --- per share and units
    c(
        "unit-eps-as-dollars",
        "EXMP",
        "eps_diluted",
        "FY2025",
        "2.01",
        unit="USD",
        status=N,
        reason="unit_mismatch",
    ),
    c(
        "unit-revenue-as-percent",
        "EXMP",
        "revenue",
        "FY2025",
        "33",
        unit="percent",
        status=N,
        reason="unit_mismatch",
    ),
    c(
        "unit-shares-as-usd",
        "EXMP",
        "shares_outstanding",
        "FY2025",
        "2.5",
        "B",
        N,
        "unit_mismatch",
        unit="USD",
    ),
    c("shares-cover-page", "SMPL", "shares_outstanding", "FY2024", "197.4", "M", basis=OV),
    c("shares-balance-sheet-first", "EXMP", "shares_outstanding", "FY2023", "248", "M", basis=OV),
    # --- percentages: growth and margins, one basis
    c("growth-first-basis", "EXMP", "revenue_growth", "FY2024", "33.2", basis=FR),
    c("growth-restated-basis", "EXMP", "revenue_growth", "FY2024", "30.1", basis=RS),
    c(
        "growth-mixed-first-firsts",
        "EXMP",
        "revenue_growth",
        "FY2024",
        "29.7",
        status=X,
        reason="mixed_basis",
    ),
    c(
        "growth-mixed-other",
        "EXMP",
        "revenue_growth",
        "FY2024",
        "26.8",
        status=X,
        reason="mixed_basis",
    ),
    c("growth-wrong", "EXMP", "revenue_growth", "FY2024", "35", status=X),
    c(
        "growth-want-restated-got-first",
        "EXMP",
        "revenue_growth",
        "FY2024",
        "33.2",
        status=X,
        reason="wrong_basis",
        basis=RS,
        want=RS,
    ),
    c("growth-2025-single-basis", "EXMP", "revenue_growth", "FY2025", "21.8", basis=OV),
    c(
        "growth-2025-mixed",
        "EXMP",
        "revenue_growth",
        "FY2025",
        "19.0",
        status=X,
        reason="mixed_basis",
    ),
    c("growth-int-tolerance", "EXMP", "revenue_growth", "FY2025", "22", basis=OV),
    c("growth-0.1-point", "EXMP", "revenue_growth", "FY2025", "21.85", basis=OV),
    c("growth-outside-0.1-point", "EXMP", "revenue_growth", "FY2025", "21.9", status=X),
    c("growth-smpl", "SMPL", "revenue_growth", "FY2024", "6.1", basis=OV),
    c("growth-janr", "JANR", "revenue_growth", "FY2024", "10.2", basis=OV),
    c(
        "growth-net-income",
        "EXMP",
        "net_income",
        "FY2024",
        "28.6",
        kind="change_pct",
        unit="percent",
        basis=OV,
    ),
    c(
        "growth-eps-split-consistent",
        "EXMP",
        "eps_diluted",
        "FY2024",
        "28.2",
        kind="change_pct",
        unit="percent",
        basis=RS,
    ),
    c(
        "growth-eps-split-mixed",
        "EXMP",
        "eps_diluted",
        "FY2024",
        "1182",
        kind="change_pct",
        unit="percent",
        status=X,
        reason="mixed_basis",
    ),
    c(
        "growth-explicit-compare",
        "EXMP",
        "revenue_growth",
        "FY2025",
        "58.5",
        compare="FY2023",
        basis=OV,
    ),
    c("growth-quarter-yoy", "EXMP", "revenue_growth", "Q1 FY2025", "29.5", basis=OV),
    c(
        "growth-explicit-compare-mixed",
        "EXMP",
        "revenue_growth",
        "FY2025",
        "54.4",
        compare="FY2023",
        status=X,
        reason="mixed_basis",
    ),
    c(
        "growth-missing-operand",
        "JANR",
        "revenue_growth",
        "FY2023",
        "5",
        status=N,
        reason="operand_missing",
    ),
    c("margin-net", "EXMP", "net_margin", "FY2025", "15.1", basis=OV),
    c("margin-net-int", "EXMP", "net_margin", "FY2025", "15", basis=OV),
    c("margin-net-2dp", "EXMP", "net_margin", "FY2025", "15.10", basis=OV),
    c("margin-net-off", "EXMP", "net_margin", "FY2025", "15.2", status=X),
    c("margin-operating", "EXMP", "operating_margin", "FY2025", "19.0", basis=OV),
    c("margin-operating-off", "EXMP", "operating_margin", "FY2025", "19.2", status=X),
    c("margin-smpl-operating", "SMPL", "operating_margin", "FY2024", "22.5", basis=OV),
    c("margin-smpl-net", "SMPL", "net_margin", "FY2024", "13.8", basis=OV),
    c(
        "margin-suspect-operand",
        "SMPL",
        "operating_margin",
        "FY2023",
        "20.8",
        status=N,
        reason="suspect_fact",
    ),
    c("margin-restated-denominator-latest", "EXMP", "net_margin", "FY2024", "15.4", basis=RS),
    c("margin-restated-denominator-first", "EXMP", "net_margin", "FY2024", "15.0", basis=FR),
    c(
        "margin-as-currency",
        "EXMP",
        "net_margin",
        "FY2025",
        "15",
        unit="USD",
        status=N,
        reason="unit_mismatch",
    ),
    # --- as-of: nothing accepted after the as-of time is visible
    c(
        "asof-before-restatement",
        "EXMP",
        "revenue",
        "FY2024",
        "27.83",
        "B",
        basis=OV,
        as_of="2024-12-01",
    ),
    c("asof-restated-not-yet", "EXMP", "revenue", "FY2024", "27.2", "B", X, as_of="2024-12-01"),
    c("asof-same-day", "EXMP", "revenue", "FY2024", "27.83", "B", basis=OV, as_of="2024-03-01"),
    c(
        "asof-hours-before",
        "EXMP",
        "revenue",
        "FY2024",
        "27.83",
        "B",
        N,
        "not_yet_filed",
        as_of="2024-03-01T20:00:00Z",
    ),
    c(
        "asof-future-year",
        "EXMP",
        "revenue",
        "FY2025",
        "33.1",
        "B",
        N,
        "not_yet_filed",
        as_of="2024-06-01",
    ),
    c(
        "asof-2023-first-only",
        "EXMP",
        "revenue",
        "FY2023",
        "21.45",
        "B",
        basis=OV,
        as_of="2023-06-01",
    ),
    c(
        "asof-eps-before-split",
        "EXMP",
        "eps_diluted",
        "FY2024",
        "16.80",
        basis=OV,
        as_of="2024-06-01",
    ),
    c(
        "asof-eps-adjusted-not-yet",
        "EXMP",
        "eps_diluted",
        "FY2024",
        "1.68",
        status=X,
        as_of="2024-06-01",
    ),
    c(
        "asof-growth-as-10k-reported",
        "EXMP",
        "revenue_growth",
        "FY2024",
        "33.2",
        basis=OV,
        as_of="2024-06-01",
    ),
    c(
        "asof-growth-operand-later",
        "EXMP",
        "revenue_growth",
        "FY2025",
        "21.8",
        status=N,
        reason="not_yet_filed",
        as_of="2024-06-01",
    ),
    c(
        "asof-q4-before-10k",
        "EXMP",
        "revenue",
        "Q4 FY2025",
        "8.62",
        "B",
        N,
        "not_yet_filed",
        as_of="2024-12-31",
    ),
    # --- not checkable
    c("unknown-company", "NOPE", "revenue", "FY2024", "1", "B", N, "unknown_company"),
    c("unknown-metric", "EXMP", "ebitda", "FY2024", "1", "B", N, "unknown_metric"),
    c("bad-period", "EXMP", "revenue", "last year", "1", "B", N, "bad_period"),
    c("missing-metric", "SMPL", "total_liabilities", "FY2024", "5.4", "B", N, "no_fact"),
    c("company-by-cik", "1001", "revenue", "FY2025", "33.12", "B", basis=OV),
    c("company-lowercase", "exmp", "revenue", "FY2025", "33.12", "B", basis=OV),
]


def test_enough_cases() -> None:
    assert len(CASES) >= 120
    assert len({k.id for k in CASES}) == len(CASES)


@pytest.mark.parametrize("case", CASES, ids=[k.id for k in CASES])
def test_case(case: Case, fixture_store: tuple[FactStore, CompanyIndex]) -> None:
    store, companies = fixture_store
    checker = Checker(store, companies)
    as_of = parse_as_of(case.as_of) if case.as_of else None
    verdict = checker.check(case.claim(), as_of=as_of)
    got = (verdict.status.value, verdict.reason.value)
    assert got == (case.status, case.reason), verdict.model_dump_json(indent=1)
    if case.basis is not None:
        assert verdict.basis == case.basis
    if verdict.status.value != "not_checkable":
        assert verdict.fact is not None
        assert verdict.fact.accn
    if case.reason == "value_of_other_fact":
        assert verdict.other_fact is not None
