"""Every filed version of a figure, ordered by acceptance time, and the kind of change.

Definitions (docs/DESIGN.md, "Versions"; chosen to match `edgar-pit` so the two compare):

- Rows are grouped by company, tag, unit and period (start, end).
- Within a group, rows are ordered by the time they became public. A new *version* starts
  when the value differs from the previous version's value (a later filing that repeats a
  value adds a row to that version; `edgar-pit` counts it as a version of kind ``none``, so
  version numbers differ between the two while kinds agree).
- Every later version is compared with the *first* version, as `edgar-pit` does
  (``transform/models/fundamentals_pit.sql``): a change above 0.5% of the first value is a
  restatement, at or below 0.5% a ``revision``.
- On a per-share value or a share count, a restatement whose ratio to the first value (either
  way) is within 0.5% of one of 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 40, 50 or 100 is a
  ``split_adjustment``; every other restatement is a ``restatement``.
- A value that differs from another version of the same period by a factor of 1,000 or
  1,000,000, or only in sign, is ``suspect`` and is never used to contradict a claim.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from addsup.facts.model import FactRow

RESTATEMENT_THRESHOLD = Decimal("0.005")
SPLIT_FACTOR_TOLERANCE = Decimal("0.005")
SPLIT_FACTORS = (2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 40, 50, 100)
SUSPECT_FACTORS = (Decimal(1000), Decimal(1_000_000))
SUSPECT_TOLERANCE = Decimal("0.005")
PER_SHARE_UNITS = frozenset({"USD/shares", "USD-per-shares", "shares"})


class ChangeKind(StrEnum):
    FIRST = "first"
    REVISION = "revision"
    RESTATEMENT = "restatement"
    SPLIT_ADJUSTMENT = "split_adjustment"


class Basis(StrEnum):
    FIRST_REPORTED = "first_reported"
    RESTATED = "restated"
    ONLY_VERSION = "only_version"


@dataclass(frozen=True)
class Version:
    value: Decimal
    rows: tuple[FactRow, ...]  # every filing that stated this value, in order
    kind: ChangeKind
    suspect: bool = False
    factor: Decimal | None = None  # for a split adjustment: old / new

    @property
    def first(self) -> FactRow:
        return self.rows[0]

    @property
    def accepted(self) -> datetime:
        return self.rows[0].visible_at


@dataclass
class History:
    cik: int
    tag: str
    unit: str
    start: date | None
    end: date
    versions: list[Version] = field(default_factory=list)

    @property
    def usable(self) -> list[Version]:
        return [v for v in self.versions if not v.suspect]

    @property
    def changed(self) -> bool:
        return len({v.value for v in self.usable}) > 1

    def basis_of(self, version: Version) -> Basis:
        usable = self.usable
        if len(usable) <= 1:
            return Basis.ONLY_VERSION
        return Basis.FIRST_REPORTED if version is usable[0] else Basis.RESTATED

    def by_basis(self, basis: Basis) -> Version | None:
        usable = self.usable
        if not usable:
            return None
        if basis is Basis.FIRST_REPORTED:
            return usable[0]
        return usable[-1]

    @property
    def kinds(self) -> list[ChangeKind]:
        return [v.kind for v in self.versions[1:]]


def relative_change(old: Decimal, new: Decimal) -> Decimal:
    if old == 0:
        return Decimal(0) if new == 0 else Decimal("Infinity")
    return abs(new - old) / abs(old)


def near_whole_factor(old: Decimal, new: Decimal) -> Decimal | None:
    """Return old/new when old/new or new/old is within 0.5% of a known split factor."""
    if old == 0 or new == 0 or (old > 0) != (new > 0):
        return None
    a, b = abs(old), abs(new)
    ratio = a / b if a >= b else b / a
    whole = ratio.to_integral_value()
    if int(whole) not in SPLIT_FACTORS:
        return None
    if abs(ratio - whole) <= SPLIT_FACTOR_TOLERANCE * whole:
        return (a / b).quantize(Decimal("0.0001"))
    return None


def is_suspect_pair(a: Decimal, b: Decimal) -> bool:
    """True when a and b differ by a factor of 1,000 or 1,000,000, or only in sign."""
    if a == 0 or b == 0:
        return False
    if a == -b:
        return True
    big, small = (abs(a), abs(b)) if abs(a) >= abs(b) else (abs(b), abs(a))
    return any(abs(big / small - f) / f <= SUSPECT_TOLERANCE for f in SUSPECT_FACTORS)


def classify(first: Decimal, new: Decimal, unit: str) -> tuple[ChangeKind, Decimal | None]:
    """Kind of a later version, compared with the first version's value."""
    if first == 0:
        return (ChangeKind.REVISION, None)
    if relative_change(first, new) <= RESTATEMENT_THRESHOLD:
        return ChangeKind.REVISION, None
    if unit in PER_SHARE_UNITS:
        factor = near_whole_factor(first, new)
        if factor is not None:
            return ChangeKind.SPLIT_ADJUSTMENT, factor
    return ChangeKind.RESTATEMENT, None


def build_history(rows: Sequence[FactRow]) -> History:
    """Build the history of one group (same company, tag, unit and period)."""
    ordered = sorted(rows, key=lambda r: (r.visible_at, r.accn))
    head = ordered[0]
    hist = History(head.cik, head.tag, head.unit, head.start, head.end)
    pending: list[list[FactRow]] = []
    for row in ordered:
        if pending and pending[-1][0].val == row.val:
            pending[-1].append(row)
        else:
            pending.append([row])
    filings_per_value: dict[Decimal, int] = defaultdict(int)
    for g in pending:
        filings_per_value[g[0].val] += len(g)
    suspect = _suspect_values(filings_per_value)
    for i, group in enumerate(pending):
        if i == 0:
            kind, factor = ChangeKind.FIRST, None
        else:
            kind, factor = classify(pending[0][0].val, group[0].val, head.unit)
        hist.versions.append(
            Version(
                group[0].val, tuple(group), kind, suspect=group[0].val in suspect, factor=factor
            )
        )
    return hist


def _suspect_values(counts: dict[Decimal, int]) -> set[Decimal]:
    """Values in a suspect relation to another value; when one side has more filings
    behind it, only the other side is suspect, otherwise both are."""
    distinct = sorted(counts)
    out: set[Decimal] = set()
    for i, a in enumerate(distinct):
        for b in distinct[i + 1 :]:
            if is_suspect_pair(a, b):
                if counts[a] > counts[b]:
                    out.add(b)
                elif counts[b] > counts[a]:
                    out.add(a)
                else:
                    out.update((a, b))
    return out


GroupKey = tuple[int, str, str, date | None, date]


def histories(rows: Iterable[FactRow]) -> dict[GroupKey, History]:
    groups: dict[GroupKey, list[FactRow]] = defaultdict(list)
    for r in rows:
        groups[(r.cik, r.tag, r.unit, r.start, r.end)].append(r)
    return {k: build_history(v) for k, v in groups.items()}
