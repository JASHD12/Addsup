"""The nine arms (plus V0), as plain functions over one model gateway."""

from __future__ import annotations

from addsup.analyst.arms.base import ArmContext, ArmFn, ArmResult, execute
from addsup.analyst.arms.review import v4, v5, v5p
from addsup.analyst.arms.single import v0, v1, v1t
from addsup.analyst.arms.team import v2, v3
from addsup.analyst.arms.v6 import v6
from addsup.analyst.arms.vote import vs
from addsup.analyst.question import Question

ARMS: dict[str, ArmFn] = {
    "V0": v0,
    "V1": v1,
    "V1T": v1t,
    "V2": v2,
    "V3": v3,
    "V4": v4,
    "VS": vs,
    "V5": v5,
    "V5P": v5p,
    "V6": v6,
}


def run_arm(arm: str, ctx: ArmContext, question: Question) -> ArmResult:
    if arm not in ARMS:
        raise KeyError(f"unknown arm {arm}; one of {', '.join(ARMS)}")
    return execute(arm, ARMS[arm], ctx, question)


__all__ = ["ARMS", "ArmContext", "ArmResult", "run_arm"]
