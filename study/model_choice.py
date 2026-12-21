"""T301: the model choice rule, free GPU hours per arm, and the hosted cost table.

Rule (design, Study 1): the largest candidate that completes at least 95% of development
answers with a valid structure inside the cap on the free GPU. "Largest" is by total
parameters; a candidate that failed to load counts as 0% complete.

Inputs are pilot records: per candidate, the statuses of its development answers and the
tokens and seconds they took. Nothing here calls a model.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from addsup.stats import wilson

MIN_COMPLETE = 0.95
FREE_HOURS_PER_WEEK = 30.0


@dataclass(frozen=True)
class Candidate:
    id: str
    revision: str
    licence: str
    params_b: float
    thinking_switch: bool
    raw: Mapping[str, Any]


def read_candidates(path: Path = Path("study/models.yaml")) -> list[Candidate]:
    data = yaml.safe_load(path.read_text())
    out = []
    for c in data["candidates"]:
        if c["licence"] not in ("apache-2.0", "mit"):
            raise ValueError(f"{c['id']}: licence {c['licence']} is not Apache-2.0 or MIT")
        out.append(
            Candidate(
                id=c["id"],
                revision=c["revision"],
                licence=c["licence"],
                params_b=float(c["params_b"]),
                thinking_switch=bool(c.get("thinking_switch", False)),
                raw=c,
            )
        )
    return out


@dataclass(frozen=True)
class PilotOutcome:
    candidate: str
    answers: int
    complete: int  # status "ok": a valid structure inside the cap

    @property
    def rate(self) -> float:
        return self.complete / self.answers if self.answers else 0.0


def outcome_from_statuses(candidate: str, statuses: Sequence[str]) -> PilotOutcome:
    return PilotOutcome(candidate, len(statuses), sum(s == "ok" for s in statuses))


def choose(candidates: Sequence[Candidate], outcomes: Mapping[str, PilotOutcome]) -> dict[str, Any]:
    """Apply the rule. Returns the choice and, for every candidate, why it was or was not."""
    table = []
    for c in sorted(candidates, key=lambda c: -c.params_b):
        o = outcomes.get(c.id, PilotOutcome(c.id, 0, 0))
        lo, hi = wilson(o.complete, o.answers)
        table.append(
            {
                "id": c.id,
                "revision": c.revision,
                "params_b": c.params_b,
                "answers": o.answers,
                "complete": o.complete,
                "rate": o.rate,
                "interval": [lo, hi],
                "passes": o.answers > 0 and o.rate >= MIN_COMPLETE,
            }
        )
    chosen = next((row for row in table if row["passes"]), None)
    return {
        "rule": f"largest candidate with at least {MIN_COMPLETE:.0%} complete answers",
        "chosen": chosen["id"] if chosen else None,
        "revision": chosen["revision"] if chosen else None,
        "table": table,
    }


def gpu_hours(
    tokens_per_answer: Mapping[str, float],
    tokens_per_second: float,
    answers_per_arm: int,
    overhead: float = 1.2,
) -> dict[str, Any]:
    """Free GPU hours per arm from the pilot's mean tokens per answer and the measured
    serving throughput (tokens a second at the pilot's concurrency)."""
    per_arm = {
        arm: overhead * t * answers_per_arm / tokens_per_second / 3600
        for arm, t in tokens_per_answer.items()
    }
    total = sum(per_arm.values())
    return {
        "per_arm_hours": per_arm,
        "total_hours": total,
        "weeks_at_free_quota": total / FREE_HOURS_PER_WEEK,
    }


def hosted_cost(
    tokens_in: Mapping[str, float],
    tokens_out: Mapping[str, float],
    price_in_per_million: float,
    price_out_per_million: float,
    answers_per_arm: int,
    arms: Sequence[str] = ("V1", "V3", "V5", "V6"),
) -> dict[str, Any]:
    """Cost table for the optional hosted replication (T311, H4). Prices come from the
    owner, in the currency of the line approved in HUMAN_TODO.md; none is assumed here."""
    rows = {}
    for arm in arms:
        cost = answers_per_arm * (
            tokens_in.get(arm, 0) * price_in_per_million / 1e6
            + tokens_out.get(arm, 0) * price_out_per_million / 1e6
        )
        rows[arm] = round(cost, 2)
    return {"per_arm": rows, "total": round(sum(rows.values()), 2)}
