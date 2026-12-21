"""T111: outside checks of the fact layer.

1. Agreement with `edgar-pit` (MIT) on random queries (company, metric, period, as-of): our
   latest visible value against its ``asof`` answer, read from a CSV export of its
   ``fundamentals_pit`` table (columns cik, field, period_start, period_end, period_type,
   accession, acceptance_ts, value, version). `edgar-pit` is not on PyPI and needs dbt, so
   it is run apart and exported; nothing of its code is copied.
2. Agreement with the answer key of Filing-Evidence (data CC BY 4.0): for gold facts whose
   concept is one of our tags and that have no dimensions, the value of the same tag, period
   and accession in our snapshot.
"""

from __future__ import annotations

import csv
import random
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from addsup.facts.concepts import ALL_TAGS, METRICS
from addsup.facts.coverage import last_complete_year
from addsup.facts.periods import PeriodSpec
from addsup.facts.sec import FactStore
from addsup.stats import wilson
from addsup.verify.resolve import Resolver

# Our metric name -> edgar-pit field name. Checked against its config/concept_map.yaml when
# the export is made; edit here if its names differ.
EDGAR_PIT_FIELDS = {
    "revenue": "revenue",
    "operating_income": "operating_income",
    "net_income": "net_income",
    "eps_diluted": "eps_diluted",
    "total_assets": "total_assets",
    "total_liabilities": "total_liabilities",
    "shareholders_equity": "stockholders_equity",
    "operating_cash_flow": "operating_cash_flow",
    "cash": "cash_and_equivalents",
    "shares_outstanding": "shares_outstanding",
}


@dataclass(frozen=True)
class PitRow:
    cik: int
    field: str
    start: date | None
    end: date
    accession: str
    accepted: datetime
    value: Decimal


def read_edgar_pit(path: Path) -> list[PitRow]:
    out = []
    with path.open() as fh:
        for r in csv.DictReader(fh):
            out.append(
                PitRow(
                    cik=int(r["cik"]),
                    field=r["field"],
                    start=date.fromisoformat(r["period_start"]) if r.get("period_start") else None,
                    end=date.fromisoformat(r["period_end"]),
                    accession=r["accession"],
                    accepted=datetime.fromisoformat(
                        r["acceptance_ts"].replace("Z", "+00:00")
                    ).astimezone(UTC),
                    value=Decimal(r["value"]),
                )
            )
    return out


def pit_asof(
    rows: Iterable[PitRow], cik: int, field: str, end: date, annual: bool, as_of: datetime
) -> Decimal | None:
    cands = [
        r
        for r in rows
        if r.cik == cik
        and r.field == field
        and r.end == end
        and r.accepted <= as_of
        and ((r.start is not None and (r.end - r.start).days > 300) == annual or r.start is None)
    ]
    if not cands:
        return None
    return max(cands, key=lambda r: (r.accepted, r.accession)).value


def compare_edgar_pit(
    store: FactStore, pit: list[PitRow], ciks: list[int], n: int = 1000, seed: int = 20261221
) -> dict[str, Any]:
    rng = random.Random(seed)
    agree = disagree = missing = 0
    examples: list[dict[str, Any]] = []
    tries = 0
    while agree + disagree < n and tries < n * 20 and ciks:
        tries += 1
        cik = rng.choice(ciks)
        metric = rng.choice(list(METRICS))
        last = last_complete_year(store, cik, None)
        if last is None:
            continue
        fy = rng.randint(last - 2, last)
        hist0 = Resolver(store, cik, None).history(METRICS[metric], PeriodSpec(fy))
        if hist0 is None or not hist0.usable:
            continue
        first_seen = hist0.usable[0].accepted
        as_of = first_seen + (datetime.now(UTC) - first_seen) * rng.random()
        hist = Resolver(store, cik, as_of).history(METRICS[metric], PeriodSpec(fy))
        ours = hist.usable[-1].value if hist and hist.usable else None
        theirs = pit_asof(
            pit, cik, EDGAR_PIT_FIELDS[metric], hist0.end, hist0.start is not None, as_of
        )
        if ours is None or theirs is None:
            missing += 1
            continue
        if abs(ours - theirs) <= abs(theirs) * Decimal("0.0001"):
            agree += 1
        else:
            disagree += 1
            if len(examples) < 50:
                examples.append(
                    {
                        "cik": cik,
                        "metric": metric,
                        "fy": fy,
                        "as_of": as_of.isoformat(),
                        "ours": str(ours),
                        "edgar_pit": str(theirs),
                    }
                )
    total = agree + disagree
    lo, hi = wilson(agree, total)
    return {
        "queries": total,
        "agree": agree,
        "disagree": disagree,
        "missing": missing,
        "agreement": agree / total if total else None,
        "low": lo,
        "high": hi,
        "disagreements": examples,
    }


def compare_filing_evidence(
    store: FactStore, questions: Iterable[Mapping[str, Any]]
) -> dict[str, Any]:
    """Gold rows of Filing-Evidence against our rows of the same accession."""
    agree = disagree = missing = 0
    examples: list[dict[str, Any]] = []
    for q in questions:
        gold = q.get("gold") or {}
        if gold.get("status") != "found" or gold.get("dims"):
            continue
        concept = str(gold.get("concept", ""))
        tag = concept.split(":", 1)[-1]
        if tag not in ALL_TAGS:
            continue
        period = gold.get("period") or {}
        end = period.get("instant") or period.get("end")
        start = period.get("start")
        accn = q.get("accession")
        rows = [
            r
            for cik in store.ciks
            for r in store.facts(cik, [tag])
            if r.accn == accn
            and r.end.isoformat() == end
            and ((r.start.isoformat() if r.start else None) == start)
        ]
        if not rows:
            missing += 1
            continue
        value = Decimal(str(gold["value"]))
        if gold.get("negative") and value > 0:
            value = -value
        if any(abs(r.val - value) <= abs(value) * Decimal("0.0001") for r in rows):
            agree += 1
        else:
            disagree += 1
            if len(examples) < 50:
                examples.append(
                    {
                        "id": q.get("id"),
                        "tag": tag,
                        "gold": str(value),
                        "ours": [str(r.val) for r in rows],
                    }
                )
    total = agree + disagree
    lo, hi = wilson(agree, total)
    return {
        "compared": total,
        "agree": agree,
        "disagree": disagree,
        "missing": missing,
        "agreement": agree / total if total else None,
        "low": lo,
        "high": hi,
        "disagreements": examples,
    }
