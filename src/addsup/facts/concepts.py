"""The ten metrics of version 1 and the XBRL tags behind each, with fallbacks (T102).

A metric resolves to the first tag in its list that has a value for the period asked; the
order is the order of preference. T102 measures on the snapshot how often each tag wins and
which companies are left without a value (`scripts/coverage.py`).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Shape(StrEnum):
    FLOW = "flow"  # a duration: revenue, income, cash flow
    INSTANT = "instant"  # a balance at a date


class Unit(StrEnum):
    USD = "USD"
    USD_PER_SHARE = "USD/shares"
    SHARES = "shares"
    PERCENT = "percent"


@dataclass(frozen=True)
class Metric:
    name: str
    label: str
    shape: Shape
    unit: Unit
    tags: tuple[str, ...]
    additive: bool  # may a fourth quarter be derived as year minus nine months
    aliases: tuple[str, ...] = ()

    @property
    def per_share_or_count(self) -> bool:
        return self.unit in (Unit.USD_PER_SHARE, Unit.SHARES)


METRICS: dict[str, Metric] = {
    m.name: m
    for m in [
        Metric(
            "revenue",
            "Revenue",
            Shape.FLOW,
            Unit.USD,
            (
                "Revenues",
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax",
                "SalesRevenueNet",
                "SalesRevenueGoodsNet",
                "SalesRevenueServicesNet",
                "RevenuesNetOfInterestExpense",
            ),
            additive=True,
            aliases=("revenue", "revenues", "sales", "net sales", "total revenue", "turnover"),
        ),
        Metric(
            "operating_income",
            "Operating income",
            Shape.FLOW,
            Unit.USD,
            ("OperatingIncomeLoss",),
            additive=True,
            aliases=(
                "operating income",
                "operating profit",
                "income from operations",
                "operating loss",
            ),
        ),
        Metric(
            "net_income",
            "Net income",
            Shape.FLOW,
            Unit.USD,
            ("NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"),
            additive=True,
            aliases=("net income", "net profit", "net earnings", "profit", "net loss"),
        ),
        Metric(
            "eps_diluted",
            "Diluted earnings per share",
            Shape.FLOW,
            Unit.USD_PER_SHARE,
            ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"),
            additive=False,
            aliases=("diluted earnings per share", "diluted eps", "earnings per share", "eps"),
        ),
        Metric(
            "total_assets",
            "Total assets",
            Shape.INSTANT,
            Unit.USD,
            ("Assets",),
            additive=False,
            aliases=("total assets", "assets"),
        ),
        Metric(
            "total_liabilities",
            "Total liabilities",
            Shape.INSTANT,
            Unit.USD,
            ("Liabilities",),
            additive=False,
            aliases=("total liabilities", "liabilities"),
        ),
        Metric(
            "shareholders_equity",
            "Shareholders' equity",
            Shape.INSTANT,
            Unit.USD,
            (
                "StockholdersEquity",
                "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
            ),
            additive=False,
            aliases=(
                "shareholders' equity",
                "stockholders' equity",
                "shareholders equity",
                "stockholders equity",
                "total equity",
                "equity",
            ),
        ),
        Metric(
            "operating_cash_flow",
            "Operating cash flow",
            Shape.FLOW,
            Unit.USD,
            (
                "NetCashProvidedByUsedInOperatingActivities",
                "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
            ),
            additive=True,
            aliases=(
                "operating cash flow",
                "cash from operations",
                "cash provided by operating activities",
                "cash flow from operations",
            ),
        ),
        Metric(
            "cash",
            "Cash and equivalents",
            Shape.INSTANT,
            Unit.USD,
            (
                "CashAndCashEquivalentsAtCarryingValue",
                "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
                "Cash",
            ),
            additive=False,
            aliases=("cash and cash equivalents", "cash and equivalents", "cash"),
        ),
        Metric(
            "shares_outstanding",
            "Shares outstanding",
            Shape.INSTANT,
            Unit.SHARES,
            ("EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"),
            additive=False,
            aliases=("shares outstanding", "outstanding shares", "share count"),
        ),
    ]
}


@dataclass(frozen=True)
class Derived:
    name: str
    label: str
    numerator: str
    denominator: str | None  # None for growth: same metric, prior period
    aliases: tuple[str, ...] = ()


DERIVED: dict[str, Derived] = {
    d.name: d
    for d in [
        Derived(
            "revenue_growth",
            "Revenue growth",
            "revenue",
            None,
            aliases=(
                "revenue growth",
                "revenue grew",
                "sales growth",
                "revenue rose",
                "revenue increased",
                "revenue fell",
                "revenue declined",
            ),
        ),
        Derived(
            "net_margin",
            "Net margin",
            "net_income",
            "revenue",
            aliases=("net margin", "net profit margin"),
        ),
        Derived(
            "operating_margin",
            "Operating margin",
            "operating_income",
            "revenue",
            aliases=("operating margin",),
        ),
    ]
}

ALL_TAGS: frozenset[str] = frozenset(t for m in METRICS.values() for t in m.tags)


def metric_for_tag(tag: str) -> Metric | None:
    for m in METRICS.values():
        if tag in m.tags:
            return m
    return None
