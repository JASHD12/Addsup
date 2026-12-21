"""Agreement between the checker and the referee (T110).

The referee lives in ``referee/`` and is run as its own program; this module only reads its
output (JSON lines with ``id, status, reason, basis``). It never imports ``referee``.
Each disagreement goes onto a sheet for T309, where it is decided by reading the filing.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from addsup.service import Service
from addsup.verify.claims import Claim

STATUSES = ("verified", "contradicted", "not_checkable")


@dataclass(frozen=True)
class Outcome:
    id: str
    status: str
    reason: str
    basis: str | None = None


@dataclass
class Agreement:
    n_main: int
    n_referee: int
    paired: int
    same_status: int
    same_reason: int
    kappa: float | None
    table: dict[str, dict[str, int]]
    only_main: list[str] = field(default_factory=list)
    only_referee: list[str] = field(default_factory=list)
    disagreements: list[dict[str, Any]] = field(default_factory=list)

    @property
    def status_rate(self) -> float | None:
        return self.same_status / self.paired if self.paired else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_main": self.n_main,
            "n_referee": self.n_referee,
            "paired": self.paired,
            "same_status": self.same_status,
            "same_reason": self.same_reason,
            "status_rate": self.status_rate,
            "kappa": self.kappa,
            "table": self.table,
            "only_main": self.only_main,
            "only_referee": self.only_referee,
            "disagreements": self.disagreements,
        }


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def outcomes(rows: Iterable[Mapping[str, Any]]) -> dict[str, Outcome]:
    out: dict[str, Outcome] = {}
    for r in rows:
        key = str(r["id"])
        if key in out:
            raise ValueError(f"duplicate claim id {key!r}")
        out[key] = Outcome(key, str(r["status"]), str(r["reason"]), r.get("basis"))
    return out


_CLAIM_FIELDS = set(Claim.model_fields)


def main_outcomes(
    service: Service, claims: Iterable[Mapping[str, Any]], as_of: datetime | None
) -> dict[str, Outcome]:
    """Run the checker on claim rows that carry an ``id``."""
    rows = list(claims)
    parsed = [
        Claim.model_validate({k: v for k, v in r.items() if k in _CLAIM_FIELDS}) for r in rows
    ]
    report = service.verify_claims(parsed, as_of)
    out: dict[str, Outcome] = {}
    for r, v in zip(rows, report.verdicts, strict=True):
        key = str(r["id"])
        out[key] = Outcome(key, v.status.value, v.reason.value, v.basis)
    return out


def cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    n = len(pairs)
    if n == 0:
        return None
    observed = sum(a == b for a, b in pairs) / n
    left = Counter(a for a, _ in pairs)
    right = Counter(b for _, b in pairs)
    expected = sum(left[k] * right[k] for k in set(left) | set(right)) / (n * n)
    if expected == 1:
        return 1.0 if observed == 1 else None
    return (observed - expected) / (1 - expected)


def compare(main: Mapping[str, Outcome], ref: Mapping[str, Outcome]) -> Agreement:
    ids = sorted(set(main) & set(ref))
    table = {a: dict.fromkeys(STATUSES, 0) for a in STATUSES}
    pairs: list[tuple[str, str]] = []
    same_reason = 0
    disagreements: list[dict[str, Any]] = []
    for i in ids:
        m, r = main[i], ref[i]
        table.setdefault(m.status, {}).setdefault(r.status, 0)
        table[m.status][r.status] += 1
        pairs.append((m.status, r.status))
        if m.status == r.status and m.reason == r.reason:
            same_reason += 1
        else:
            disagreements.append(
                {
                    "id": i,
                    "main": {"status": m.status, "reason": m.reason, "basis": m.basis},
                    "referee": {"status": r.status, "reason": r.reason, "basis": r.basis},
                    "decision": None,
                }
            )
    return Agreement(
        n_main=len(main),
        n_referee=len(ref),
        paired=len(ids),
        same_status=sum(a == b for a, b in pairs),
        same_reason=same_reason,
        kappa=cohen_kappa(pairs),
        table=table,
        only_main=sorted(set(main) - set(ref)),
        only_referee=sorted(set(ref) - set(main)),
        disagreements=disagreements,
    )


def render(a: Agreement) -> str:
    rate = "n/a" if a.status_rate is None else f"{a.status_rate:.3f}"
    kappa = "n/a" if a.kappa is None else f"{a.kappa:.3f}"
    lines = [
        f"claims: checker {a.n_main}, referee {a.n_referee}, paired {a.paired}",
        f"same status: {a.same_status} ({rate}); same status and reason: {a.same_reason}",
        f"Cohen's kappa on status: {kappa}",
        "",
        "checker \\ referee  " + "  ".join(f"{s:>13}" for s in STATUSES),
    ]
    for s in STATUSES:
        row = a.table.get(s, {})
        lines.append(f"{s:>17}  " + "  ".join(f"{row.get(t, 0):>13}" for t in STATUSES))
    lines.append("")
    lines.append(f"disagreements for T309: {len(a.disagreements)}")
    if a.only_main or a.only_referee:
        lines.append(
            f"unpaired: checker only {len(a.only_main)}, referee only {len(a.only_referee)}"
        )
    return "\n".join(lines)
