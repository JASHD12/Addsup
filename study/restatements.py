"""Count restated and split-adjusted figures (T008).

For the study companies and the ten metrics over the study window: how many facts have more
than one filed version, by kind; the share of verdicts that would flip between the first and
the last filed value (a claim stating the first value, written with three significant
digits, is contradicted when the restated value is asked for); the clearest examples; the
first-screen example; and whether the restated stratum of Study 1 is confirmatory (at least
25 test companies with such a figure in the window).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from addsup.facts.concepts import METRICS
from addsup.facts.coverage import last_complete_year
from addsup.facts.periods import PeriodSpec
from addsup.facts.sec import FactStore
from addsup.facts.versions import ChangeKind, relative_change
from addsup.verify.resolve import Resolver
from addsup.verify.tolerance import level_matches

CONFIRMATORY_MIN = 25


@dataclass(frozen=True)
class Example:
    cik: int
    name: str
    metric: str
    period: str
    kind: str
    first: str
    first_accn: str
    last: str
    last_accn: str
    change: float


def three_sig(x: Decimal) -> tuple[Decimal, str]:
    if x == 0:
        return x, "0"
    q = Decimal(1).scaleb(x.adjusted() - 2)
    r = x.quantize(q) if q < 1 else (x / q).quantize(Decimal(1)) * q
    return r, format(r.normalize() if q >= 1 else r, "f")


def flips(first: Decimal, last: Decimal) -> bool:
    value, text = three_sig(first)
    return not level_matches(value, text, Decimal(1), last)


def count(
    store: FactStore,
    ciks: list[int],
    test_ciks: set[int],
    as_of: datetime | None,
    years: int = 3,
    examples: int = 20,
) -> dict[str, Any]:
    kinds: Counter[str] = Counter()
    by_metric: Counter[str] = Counter()
    facts = multi = flipped = 0
    companies_with: set[int] = set()
    found: list[Example] = []
    for cik in ciks:
        last = last_complete_year(store, cik, as_of)
        if last is None:
            continue
        resolver = Resolver(store, cik, as_of)
        for name, metric in METRICS.items():
            for fy in range(last - years + 1, last + 1):
                hist = resolver.history(metric, PeriodSpec(fy))
                if hist is None or not hist.usable:
                    continue
                facts += 1
                usable = hist.usable
                if len({v.value for v in usable}) < 2:
                    continue
                multi += 1
                kind = max((v.kind for v in usable[1:]), key=_kind_rank)
                kinds[kind.value] += 1
                by_metric[name] += 1
                companies_with.add(cik)
                f, z = usable[0], usable[-1]
                if flips(f.value, z.value):
                    flipped += 1
                found.append(
                    Example(
                        cik,
                        store.names.get(cik, str(cik)),
                        name,
                        f"FY{fy}",
                        kind.value,
                        str(f.value),
                        f.first.accn,
                        str(z.value),
                        z.first.accn,
                        float(relative_change(f.value, z.value)),
                    )
                )
    found.sort(key=lambda e: (e.kind != ChangeKind.SPLIT_ADJUSTMENT.value, -e.change))
    first_screen = next(
        (e for e in found if e.kind == "split_adjustment" and e.metric == "eps_diluted"),
        found[0] if found else None,
    )
    test_with = len(companies_with & test_ciks)
    return {
        "companies": len(ciks),
        "facts": facts,
        "facts_with_more_than_one_version": multi,
        "share_with_more_than_one_version": multi / facts if facts else 0.0,
        "by_kind": dict(kinds),
        "by_metric": dict(by_metric),
        "verdict_flips": flipped,
        "share_flips_of_all_facts": flipped / facts if facts else 0.0,
        "share_flips_of_multi_version": flipped / multi if multi else 0.0,
        "companies_with_restated_or_split": len(companies_with),
        "test_companies_with_restated_or_split": test_with,
        "restated_stratum_confirmatory": test_with >= CONFIRMATORY_MIN,
        "first_screen_example": asdict(first_screen) if first_screen else None,
        "examples": [asdict(e) for e in found[:examples]],
    }


def _kind_rank(k: ChangeKind) -> int:
    return {ChangeKind.REVISION: 0, ChangeKind.RESTATEMENT: 1, ChangeKind.SPLIT_ADJUSTMENT: 2}.get(
        k, 0
    )
