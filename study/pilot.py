"""T303: the pilot's three decisions, each by a written rule.

1. Cap: the token cap per answer is the smallest value on a fixed grid at which V1
   completes at least 95% of development answers with a valid structure, times a factor
   for the multi-agent arms (registered: 3). The grid and the factor are in the
   registration; this code only applies them.
2. Floor rule: if V1's contradicted share on development data is under 2%, the main run
   uses the harder question set.
3. Size rule: the number of test companies, between 50 and 130, that brings the expected
   half-width of the first contrast (V3 vs V1) to 2.5 points or less, within the free GPU
   hours of two weeks. If no number does both, the largest number the hours allow (at
   least 50) is used and the expected half-width is reported.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from typing import Any

CAP_GRID = (4_000, 6_000, 8_000, 12_000, 16_000, 24_000, 32_000)
CAP_FACTOR = 3
FLOOR = 0.02
MIN_COMPANIES, MAX_COMPANIES = 50, 130
TARGET_HALF_WIDTH = 2.5
FREE_HOURS_TWO_WEEKS = 60.0
Z = 1.959963984540054


def choose_cap(v1_tokens: Sequence[int | None], grid: Sequence[int] = CAP_GRID) -> dict[str, Any]:
    """``v1_tokens``: tokens each development answer of V1 needed with no cap (None for
    an answer that never produced a valid structure)."""
    n = len(v1_tokens)
    for g in grid:
        done = sum(t is not None and t <= g for t in v1_tokens)
        if n and done / n >= 0.95:
            return {"v1_cap": g, "cap": g * CAP_FACTOR, "v1_complete_share": done / n}
    return {"v1_cap": None, "cap": None, "v1_complete_share": None, "note": "no grid value works"}


def floor_rule(v1_contradicted: int, v1_checkable: int) -> dict[str, Any]:
    share = v1_contradicted / v1_checkable if v1_checkable else 0.0
    return {"v1_share": share, "floor": FLOOR, "use_harder_set": share < FLOOR}


def company_sd(diffs_by_company: Mapping[str, Sequence[float]]) -> float:
    """SD across companies of the mean paired difference (points), from the pilot."""
    means = [statistics.fmean(v) for v in diffs_by_company.values() if v]
    return statistics.stdev(means) if len(means) > 1 else float("nan")


def size_rule(
    sd_points: float,
    hours_per_company: float,
    hours: float = FREE_HOURS_TWO_WEEKS,
    lo: int = MIN_COMPANIES,
    hi: int = MAX_COMPANIES,
) -> dict[str, Any]:
    affordable = min(hi, math.floor(hours / hours_per_company)) if hours_per_company > 0 else hi
    for n in range(lo, hi + 1):
        half = Z * sd_points / math.sqrt(n)
        if half <= TARGET_HALF_WIDTH and n <= affordable:
            return {"companies": n, "expected_half_width": half, "affordable": affordable}
    n = max(lo, affordable)
    return {
        "companies": n,
        "expected_half_width": Z * sd_points / math.sqrt(n),
        "affordable": affordable,
        "note": "target not reached within the hours; the half-width is reported as is",
    }
