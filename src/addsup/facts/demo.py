"""Synthetic SEC-format demo data (snapshot name "demo"). NOT official data.

Three made-up companies, written in the format of the SEC's company-facts and submissions
files, built to exercise the matching rules: restatements, a ten-for-one split, a fourth
quarter derived from the year and nine months, a suspect value off by a factor of 1,000, a
sign-only suspect, a fallback revenue tag, a missing metric, and a 53-week year that ends in
the first days of January. The numbers are invented and describe no real company.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from addsup.facts.sec import FactStore, filings_from_submissions, rows_from_companyfacts
from addsup.facts.snapshot import Company, CompanyIndex

B = 1_000_000_000
M = 1_000_000


@dataclass
class _Filing:
    accn: str
    form: str
    filed: str
    accepted: str
    fy: int
    fp: str
    report_date: str


@dataclass
class Builder:
    cik: int
    name: str
    ticker: str
    filings: list[_Filing] = field(default_factory=list)
    facts: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    def filing(
        self, accn: str, form: str, filed: str, accepted: str, fy: int, fp: str, report_date: str
    ) -> _Filing:
        f = _Filing(accn, form, filed, accepted, fy, fp, report_date)
        self.filings.append(f)
        return f

    def fact(
        self,
        f: _Filing,
        tag: str,
        unit: str,
        end: str,
        val: float | int,
        start: str | None = None,
        taxonomy: str = "us-gaap",
    ) -> None:
        units = self.facts.setdefault(taxonomy, {}).setdefault(
            tag, {"label": tag, "description": "", "units": {}}
        )["units"]
        row: dict[str, Any] = {
            "end": end,
            "val": val,
            "accn": f.accn,
            "fy": f.fy,
            "fp": f.fp,
            "form": f.form,
            "filed": f.filed,
        }
        if start is not None:
            row = {"start": start, **row}
        units.setdefault(unit, []).append(row)

    def companyfacts(self) -> dict[str, Any]:
        return {"cik": self.cik, "entityName": self.name, "facts": self.facts}

    def submissions(self) -> dict[str, Any]:
        fs = sorted(self.filings, key=lambda f: f.accepted, reverse=True)
        return {
            "cik": str(self.cik),
            "name": self.name,
            "tickers": [self.ticker],
            "fiscalYearEnd": "",
            "filings": {
                "recent": {
                    "accessionNumber": [f.accn for f in fs],
                    "filingDate": [f.filed for f in fs],
                    "reportDate": [f.report_date for f in fs],
                    "acceptanceDateTime": [f.accepted for f in fs],
                    "form": [f.form for f in fs],
                },
                "files": [],
            },
        }


def example_corp() -> Builder:
    """EXMP: fiscal year ends on the last Sunday of January; restated revenue; a ten-for-one
    split in June 2024; quarters of FY2025; a suspect cash value."""
    b = Builder(1001, "EXAMPLE CORP", "EXMP")
    fy22 = ("2021-02-01", "2022-01-30")
    fy23 = ("2022-01-31", "2023-01-29")
    fy24 = ("2023-01-30", "2024-01-28")
    fy25 = ("2024-01-29", "2025-01-26")
    q1_24 = ("2023-01-30", "2023-04-30")
    q1 = ("2024-01-29", "2024-04-28")
    q2 = ("2024-04-29", "2024-07-28")
    q3 = ("2024-07-29", "2024-10-27")
    m9 = ("2024-01-29", "2024-10-27")

    k23 = b.filing(
        "0001001-23-000010",
        "10-K",
        "2023-03-03",
        "2023-03-03T21:05:00.000Z",
        2023,
        "FY",
        "2023-01-29",
    )
    for (s, e), v in [(fy23, 21_450 * M), (fy22, 16_000 * M)]:
        b.fact(k23, "Revenues", "USD", e, v, s)
    b.fact(k23, "OperatingIncomeLoss", "USD", fy23[1], 4_100 * M, fy23[0])
    b.fact(k23, "NetIncomeLoss", "USD", fy23[1], 3_250 * M, fy23[0])
    b.fact(k23, "NetIncomeLoss", "USD", fy22[1], 2_600 * M, fy22[0])
    b.fact(k23, "EarningsPerShareDiluted", "USD/shares", fy23[1], 13.10, fy23[0])
    b.fact(k23, "Assets", "USD", fy23[1], 52 * B)
    b.fact(k23, "Liabilities", "USD", fy23[1], 20 * B)
    b.fact(k23, "StockholdersEquity", "USD", fy23[1], 32 * B)
    b.fact(k23, "NetCashProvidedByUsedInOperatingActivities", "USD", fy23[1], 5_600 * M, fy23[0])
    b.fact(k23, "CashAndCashEquivalentsAtCarryingValue", "USD", fy23[1], 9_800 * M)
    b.fact(k23, "CommonStockSharesOutstanding", "shares", fy23[1], 248 * M)
    b.fact(
        k23,
        "EntityCommonStockSharesOutstanding",
        "shares",
        "2023-02-24",
        248_500_000,
        taxonomy="dei",
    )

    k24 = b.filing(
        "0001001-24-000012",
        "10-K",
        "2024-03-01",
        "2024-03-01T21:10:00.000Z",
        2024,
        "FY",
        "2024-01-28",
    )
    for (s, e), v in [(fy24, 27_830 * M), (fy23, 20_900 * M)]:
        b.fact(k24, "Revenues", "USD", e, v, s)
    for (s, e), v in [(fy24, 5_350 * M), (fy23, 4_100 * M)]:
        b.fact(k24, "OperatingIncomeLoss", "USD", e, v, s)
    for (s, e), v in [(fy24, 4_180 * M), (fy23, 3_250 * M)]:
        b.fact(k24, "NetIncomeLoss", "USD", e, v, s)
    for (s, e), eps in [(fy24, 16.80), (fy23, 13.10)]:
        b.fact(k24, "EarningsPerShareDiluted", "USD/shares", e, eps, s)
    for e, v in [(fy24[1], 61 * B), (fy23[1], 52 * B)]:
        b.fact(k24, "Assets", "USD", e, v)
    b.fact(k24, "Liabilities", "USD", fy24[1], 23_500 * M)
    b.fact(k24, "StockholdersEquity", "USD", fy24[1], 37_500 * M)
    b.fact(k24, "NetCashProvidedByUsedInOperatingActivities", "USD", fy24[1], 6_900 * M, fy24[0])
    b.fact(k24, "CashAndCashEquivalentsAtCarryingValue", "USD", fy24[1], 11_200 * M)
    b.fact(k24, "CommonStockSharesOutstanding", "shares", fy24[1], 249 * M)

    q1f = b.filing(
        "0001001-24-000030",
        "10-Q",
        "2024-05-29",
        "2024-05-29T20:20:00.000Z",
        2025,
        "Q1",
        "2024-04-28",
    )
    b.fact(q1f, "Revenues", "USD", q1[1], 7_900 * M, q1[0])
    b.fact(q1f, "Revenues", "USD", q1_24[1], 6_100 * M, q1_24[0])
    b.fact(q1f, "EarningsPerShareDiluted", "USD/shares", q1[1], 4.95, q1[0])
    b.fact(q1f, "CashAndCashEquivalentsAtCarryingValue", "USD", fy24[1], 11_200 * M)
    b.fact(q1f, "CashAndCashEquivalentsAtCarryingValue", "USD", q1[1], 12_000 * M)

    q2f = b.filing(
        "0001001-24-000045",
        "10-Q",
        "2024-08-28",
        "2024-08-28T20:20:00.000Z",
        2025,
        "Q2",
        "2024-07-28",
    )
    b.fact(q2f, "Revenues", "USD", q2[1], 8_200 * M, q2[0])
    b.fact(q2f, "EarningsPerShareDiluted", "USD/shares", q2[1], 0.52, q2[0])
    b.fact(q2f, "EarningsPerShareDiluted", "USD/shares", q1[1], 0.50, q1[0])

    q3f = b.filing(
        "0001001-24-000060",
        "10-Q",
        "2024-11-27",
        "2024-11-27T21:00:00.000Z",
        2025,
        "Q3",
        "2024-10-27",
    )
    b.fact(q3f, "Revenues", "USD", q3[1], 8_400 * M, q3[0])
    b.fact(q3f, "Revenues", "USD", m9[1], 24_500 * M, m9[0])
    b.fact(q3f, "NetIncomeLoss", "USD", q3[1], 1_300 * M, q3[0])
    b.fact(q3f, "NetIncomeLoss", "USD", m9[1], 3_700 * M, m9[0])
    b.fact(q3f, "EarningsPerShareDiluted", "USD/shares", m9[1], 1.48, m9[0])

    k25 = b.filing(
        "0001001-25-000011",
        "10-K",
        "2025-02-28",
        "2025-02-28T21:15:00.000Z",
        2025,
        "FY",
        "2025-01-26",
    )
    for (s, e), v in [(fy25, 33_120 * M), (fy24, 27_200 * M), (fy23, 20_900 * M)]:
        b.fact(k25, "Revenues", "USD", e, v, s)
    for (s, e), v in [(fy25, 6_300 * M), (fy24, 5_350 * M)]:
        b.fact(k25, "OperatingIncomeLoss", "USD", e, v, s)
    for (s, e), v in [(fy25, 5_000 * M), (fy24, 4_180 * M)]:
        b.fact(k25, "NetIncomeLoss", "USD", e, v, s)
    for (s, e), eps in [(fy25, 2.01), (fy24, 1.68), (fy23, 1.31)]:
        b.fact(k25, "EarningsPerShareDiluted", "USD/shares", e, eps, s)
    for e, v in [(fy25[1], 70 * B), (fy24[1], 61 * B)]:
        b.fact(k25, "Assets", "USD", e, v)
    b.fact(k25, "Liabilities", "USD", fy25[1], 26 * B)
    b.fact(k25, "StockholdersEquity", "USD", fy25[1], 44 * B)
    b.fact(k25, "NetCashProvidedByUsedInOperatingActivities", "USD", fy25[1], 8_100 * M, fy25[0])
    b.fact(k25, "CashAndCashEquivalentsAtCarryingValue", "USD", fy25[1], 13_400 * M)
    # A filing error: last year's cash in thousands instead of dollars (suspect).
    b.fact(k25, "CashAndCashEquivalentsAtCarryingValue", "USD", fy24[1], 11_200_000)
    for e, v in [(fy25[1], 2_500 * M), (fy24[1], 2_490 * M)]:
        b.fact(k25, "CommonStockSharesOutstanding", "shares", e, v)
    return b


def sample_industries() -> Builder:
    """SMPL: calendar fiscal year; revenue under a fallback tag; no total liabilities; an
    operating income of FY2023 later filed with the opposite sign (suspect)."""
    b = Builder(1002, "SAMPLE INDUSTRIES INC", "SMPL")
    y23 = ("2023-01-01", "2023-12-31")
    y24 = ("2024-01-01", "2024-12-31")
    k23 = b.filing(
        "0001002-24-000005",
        "10-K",
        "2024-02-16",
        "2024-02-16T22:01:00.000Z",
        2023,
        "FY",
        "2023-12-31",
    )
    tag = "RevenueFromContractWithCustomerExcludingAssessedTax"
    b.fact(k23, tag, "USD", y23[1], 4_812_300_000, y23[0])
    b.fact(k23, "OperatingIncomeLoss", "USD", y23[1], 1 * B, y23[0])
    b.fact(k23, "NetIncomeLoss", "USD", y23[1], 640 * M, y23[0])
    b.fact(k23, "EarningsPerShareDiluted", "USD/shares", y23[1], 3.21, y23[0])
    b.fact(k23, "Assets", "USD", y23[1], 9_100 * M)
    b.fact(k23, "StockholdersEquity", "USD", y23[1], 3_900 * M)
    k24 = b.filing(
        "0001002-25-000004",
        "10-K",
        "2025-02-14",
        "2025-02-14T22:03:00.000Z",
        2024,
        "FY",
        "2024-12-31",
    )
    for (s, e), v in [(y24, 5_104_700_000), (y23, 4_812_300_000)]:
        b.fact(k24, tag, "USD", e, v, s)
    for (s, e), v in [(y24, 1_150 * M), (y23, -1 * B)]:
        b.fact(k24, "OperatingIncomeLoss", "USD", e, v, s)
    for (s, e), v in [(y24, 702 * M), (y23, 640 * M)]:
        b.fact(k24, "NetIncomeLoss", "USD", e, v, s)
    b.fact(k24, "EarningsPerShareDiluted", "USD/shares", y24[1], 3.55, y24[0])
    b.fact(k24, "Assets", "USD", y24[1], 9_650 * M)
    b.fact(k24, "StockholdersEquity", "USD", y24[1], 4_250 * M)
    b.fact(k24, "NetCashProvidedByUsedInOperatingActivities", "USD", y24[1], 905 * M, y24[0])
    b.fact(
        k24,
        "EntityCommonStockSharesOutstanding",
        "shares",
        "2025-02-07",
        197_400_000,
        taxonomy="dei",
    )
    return b


def january_retail() -> Builder:
    """JANR: 52/53-week year; fiscal 2024 has 53 weeks and ends on 4 January 2025."""
    b = Builder(1003, "JANUARY RETAIL CO", "JANR")
    y23 = ("2023-01-01", "2023-12-30")
    y24 = ("2023-12-31", "2025-01-04")
    k23 = b.filing(
        "0001003-24-000002",
        "10-K",
        "2024-02-27",
        "2024-02-27T21:30:00.000Z",
        2023,
        "FY",
        "2023-12-30",
    )
    b.fact(k23, "Revenues", "USD", y23[1], 2_250 * M, y23[0])
    b.fact(k23, "NetIncomeLoss", "USD", y23[1], 90 * M, y23[0])
    k24 = b.filing(
        "0001003-25-000003",
        "10-K",
        "2025-03-04",
        "2025-03-04T21:30:00.000Z",
        2024,
        "FY",
        "2025-01-04",
    )
    for (s, e), v in [(y24, 2_480 * M), (y23, 2_250 * M)]:
        b.fact(k24, "Revenues", "USD", e, v, s)
    for (s, e), v in [(y24, 101 * M), (y23, 90 * M)]:
        b.fact(k24, "NetIncomeLoss", "USD", e, v, s)
    return b


BUILDERS = (example_corp, sample_industries, january_retail)


def build_store() -> tuple[FactStore, CompanyIndex]:
    store = FactStore()
    companies = []
    for make in BUILDERS:
        b = make()
        filings = filings_from_submissions(b.submissions())
        store.add(rows_from_companyfacts(b.companyfacts(), filings))
        store.names[b.cik] = b.name
        companies.append(Company(cik=b.cik, ticker=b.ticker, name=b.name))
    return store, CompanyIndex(companies)
