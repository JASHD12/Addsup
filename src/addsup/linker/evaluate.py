"""Evaluation of linkers (T502, T507) and the decision by the win rule (T508).

- Candidates: for an item, every fact key of the same company seen in its filings up to
  the item's fiscal year (what was visible to a reader of that filing).
- Primary outcome: top-1 accuracy on unseen companies, with a 95% interval by a bootstrap
  over companies (``addsup.stats.cluster_bootstrap``).
- Latency: wall time per item on the machine it runs on; the win rule reads the 95th
  percentile of the exported model on two CPU cores.
- Conformal threshold: the score margin above which the linker's top key is trusted,
  chosen on calibration items so that the error rate among accepted items stays at most
  ``alpha`` with finite-sample correction.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from addsup.linker.baselines import Ranker
from addsup.linker.data import Item
from addsup.linker.rules import FactKey
from addsup.stats import cluster_bootstrap

SESOI_POINTS = 5.0
P95_LIMIT_MS = 150.0


def candidate_pools(items: Iterable[Item]) -> dict[tuple[int, int], list[FactKey]]:
    """(cik, fy) -> the keys of that company in filings up to that fiscal year."""
    by_cik: dict[int, dict[int, set[FactKey]]] = defaultdict(lambda: defaultdict(set))
    for it in items:
        by_cik[it.cik][it.fy].add(it.key())
    out: dict[tuple[int, int], list[FactKey]] = {}
    for cik, years in by_cik.items():
        seen: set[FactKey] = set()
        for fy in sorted(years):
            seen |= years[fy]
            out[(cik, fy)] = sorted(seen, key=lambda k: (k.tag, k.period, k.unit))
    return out


@dataclass
class Result:
    ranker: str
    split: str
    n: int
    companies: int
    top1: float
    low: float
    high: float
    top5: float
    p50_ms: float
    p95_ms: float
    per_item: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if k != "per_item"}


def percentile(xs: Sequence[float], q: float) -> float:
    if not xs:
        return 0.0
    s = sorted(xs)
    i = min(len(s) - 1, max(0, round(q / 100 * (len(s) - 1))))
    return s[i]


def evaluate(
    ranker: Ranker,
    items: Sequence[Item],
    pools: dict[tuple[int, int], list[FactKey]],
    split: str = "test_companies",
    clock: Callable[[], float] = time.perf_counter,
    resamples: int = 2000,
) -> Result:
    by_company: dict[str, list[float]] = defaultdict(list)
    top5: list[float] = []
    times: list[float] = []
    rows = []
    for it in items:
        keys = pools.get((it.cik, it.fy)) or [it.key()]
        t0 = clock()
        scores = ranker.scores(it.text, keys)
        times.append((clock() - t0) * 1000)
        order = sorted(range(len(keys)), key=lambda i: (-scores[i], keys[i].tag, keys[i].period))
        gold = it.key()
        rank = next((r for r, i in enumerate(order) if keys[i] == gold), len(keys))
        top = scores[order[0]] if order else 0.0
        second = scores[order[1]] if len(order) > 1 else top - 1.0
        by_company[str(it.cik)].append(1.0 if rank == 0 else 0.0)
        top5.append(1.0 if rank < 5 else 0.0)
        rows.append({"id": it.id, "rank": rank, "margin": top - second, "candidates": len(keys)})
    if not rows:
        return Result(ranker.name, split, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    point, lo, hi = cluster_bootstrap(by_company, resamples=resamples)
    return Result(
        ranker=ranker.name,
        split=split,
        n=len(rows),
        companies=len(by_company),
        top1=point,
        low=lo,
        high=hi,
        top5=sum(top5) / len(top5),
        p50_ms=percentile(times, 50),
        p95_ms=percentile(times, 95),
        per_item=rows,
    )


def paired_difference(
    a: Result, b: Result, items: Sequence[Item], resamples: int = 2000
) -> tuple[float, float, float]:
    """Top-1 of ``a`` minus ``b`` in points, paired by item, bootstrap over companies."""
    ra = {r["id"]: r["rank"] == 0 for r in a.per_item}
    rb = {r["id"]: r["rank"] == 0 for r in b.per_item}
    diffs: dict[str, list[float]] = defaultdict(list)
    for it in items:
        if it.id in ra and it.id in rb:
            diffs[str(it.cik)].append(100.0 * (float(ra[it.id]) - float(rb[it.id])))
    return cluster_bootstrap(diffs, resamples=resamples)


def conformal_threshold(margins: Sequence[float], correct: Sequence[bool], alpha: float) -> float:
    """The smallest margin t such that, among calibration items with margin >= t, the
    corrected error rate (errors + 1) / (accepted + 1) is at most ``alpha``. Infinity if no
    threshold qualifies (the linker is then never trusted)."""
    pairs = sorted(zip(margins, correct, strict=True), key=lambda p: -p[0])
    best = float("inf")
    errors = 0
    for n, (m, ok) in enumerate(pairs, start=1):
        errors += not ok
        if (errors + 1) / (n + 1) <= alpha:
            best = m
    return best


def accuracy_at(margins: Sequence[float], correct: Sequence[bool], t: float) -> dict[str, float]:
    acc = [ok for m, ok in zip(margins, correct, strict=True) if m >= t]
    return {
        "threshold": t,
        "coverage": len(acc) / len(margins) if margins else 0.0,
        "accuracy": sum(acc) / len(acc) if acc else 0.0,
    }


def decide(
    best_model: Result,
    best_baseline: Result,
    diff: tuple[float, float, float],
    p95_ms_cpu: float,
) -> dict[str, Any]:
    """The registered win rule: at least 5 points better on unseen companies, interval above
    zero, and p95 latency within 150 ms on two CPU cores as 8-bit ONNX."""
    point, lo, hi = diff
    checks = {
        "at_least_5_points": point >= SESOI_POINTS,
        "interval_above_zero": lo > 0,
        "latency_ok": p95_ms_cpu <= P95_LIMIT_MS,
    }
    return {
        "won": all(checks.values()),
        "checks": checks,
        "model": best_model.ranker,
        "baseline": best_baseline.ranker,
        "difference_points": point,
        "interval": [lo, hi],
        "p95_ms_cpu": p95_ms_cpu,
    }
