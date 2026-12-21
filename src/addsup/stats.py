"""Small statistics used across the studies: Wilson intervals, Holm correction, exact
McNemar test, and a seeded cluster bootstrap. Plain Python, no dependencies."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping, Sequence


def wilson(successes: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval for a proportion (95% by default)."""
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def holm(pvalues: Mapping[str, float], alpha: float = 0.05) -> dict[str, dict[str, float | bool]]:
    """Holm's step-down correction. Returns adjusted p-values and rejections."""
    order = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(order)
    out: dict[str, dict[str, float | bool]] = {}
    running = 0.0
    still = True
    for i, (name, p) in enumerate(order):
        adj = min(1.0, (m - i) * p)
        running = max(running, adj)
        reject = still and p <= alpha / (m - i)
        still = still and reject
        out[name] = {"p": p, "p_holm": running, "reject": reject}
    return out


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def cluster_bootstrap(
    clusters: Mapping[str, Sequence[float]],
    stat: Callable[[list[float]], float] = lambda xs: sum(xs) / len(xs),
    resamples: int = 10_000,
    seed: int = 20261221,
    level: float = 0.95,
) -> tuple[float, float, float]:
    """Point estimate and percentile interval, resampling whole clusters (companies)."""
    keys = sorted(clusters)
    flat = [x for k in keys for x in clusters[k]]
    point = stat(flat)
    rng = random.Random(seed)
    draws = []
    for _ in range(resamples):
        sample: list[float] = []
        for _ in keys:
            sample.extend(clusters[keys[rng.randrange(len(keys))]])
        if sample:
            draws.append(stat(sample))
    draws.sort()
    lo = draws[int((1 - level) / 2 * len(draws))]
    hi = draws[min(len(draws) - 1, int((1 + level) / 2 * len(draws)))]
    return point, lo, hi
