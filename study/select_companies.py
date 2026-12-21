"""Select the study companies and split them (T005).

Rule (docs/DESIGN.md, Study 1): the 150 US filers of Form 10-K with the highest revenue in
their last complete fiscal year that have all ten metrics for three years. A seeded shuffle
makes 20 development companies and a test pool of 130. Every other company of the snapshot
is a possible training filer for the linker; the study companies never are (rule 11).
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from addsup.facts.coverage import company_coverage, revenue_of
from addsup.facts.sec import FactStore
from addsup.facts.snapshot import CompanyIndex

SEED = 20261221
N_COMPANIES = 150
N_DEV = 20


@dataclass(frozen=True)
class Selected:
    rank: int
    cik: int
    ticker: str
    name: str
    last_year: int
    revenue: float
    split: str


def select(
    store: FactStore,
    companies: CompanyIndex,
    as_of: datetime | None,
    n: int = N_COMPANIES,
    n_dev: int = N_DEV,
    seed: int = SEED,
) -> tuple[list[Selected], list[int], dict[int, list[str]]]:
    """Return (selected companies, training filers, reasons for exclusion)."""
    ranked: list[tuple[float, int, int]] = []
    excluded: dict[int, list[str]] = {}
    for cik in store.ciks:
        cov = company_coverage(store, cik, as_of)
        if not cov.complete():
            excluded[cik] = cov.missing()[:5]
            continue
        assert cov.last_year is not None
        rev = revenue_of(store, cik, cov.last_year, as_of)
        if rev is None:
            excluded[cik] = ["no revenue"]
            continue
        ranked.append((rev, cik, cov.last_year))
    ranked.sort(key=lambda t: (-t[0], t[1]))
    top = ranked[:n]
    order = [cik for _, cik, _ in top]
    rng = random.Random(seed)
    shuffled = order[:]
    rng.shuffle(shuffled)
    dev = set(shuffled[:n_dev])
    out = []
    for i, (rev, cik, year) in enumerate(top, start=1):
        c = companies.resolve(cik)
        out.append(
            Selected(
                i,
                cik,
                c.ticker if c else "",
                c.name if c else "",
                year,
                rev,
                "dev" if cik in dev else "test",
            )
        )
    chosen = {s.cik for s in out}
    training = [cik for cik in store.ciks if cik not in chosen]
    return out, training, excluded


def write(
    selected: list[Selected],
    training: list[int],
    out_dir: Path,
    seed: int = SEED,
    snapshot: str = "",
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "companies.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "rank",
                "cik",
                "ticker",
                "name",
                "last_fiscal_year",
                "revenue_usd",
                "split",
                "seed",
                "snapshot",
            ]
        )
        for s in selected:
            w.writerow(
                [
                    s.rank,
                    s.cik,
                    s.ticker,
                    s.name,
                    s.last_year,
                    f"{s.revenue:.0f}",
                    s.split,
                    seed,
                    snapshot,
                ]
            )
    (out_dir / "training_filers.txt").write_text("\n".join(str(c) for c in training) + "\n")


def read_companies(path: Path) -> list[dict[str, str]]:
    with path.open() as fh:
        return list(csv.DictReader(fh))
