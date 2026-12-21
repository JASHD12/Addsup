"""T104: versions, restatements, split adjustments and suspect values."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

import pytest

from addsup.facts.model import FactRow
from addsup.facts.versions import (
    ChangeKind,
    build_history,
    is_suspect_pair,
    near_whole_factor,
)

T0 = datetime(2024, 3, 1, 21, tzinfo=UTC)


def row(val: str, n: int, unit: str = "USD") -> FactRow:
    return FactRow(
        cik=1,
        taxonomy="us-gaap",
        tag="X",
        unit=unit,
        start=date(2023, 1, 1),
        end=date(2023, 12, 31),
        val=D(val),
        accn=f"0000000001-2{n}-000001",
        fy=2023 + n,
        fp="FY",
        form="10-K",
        filed=date(2024 + n, 3, 1),
        accepted=T0 + timedelta(days=365 * n),
    )


@pytest.mark.parametrize(
    ("first", "second", "unit", "kind"),
    [
        ("100", "100.4", "USD", ChangeKind.REVISION),
        ("100", "100.6", "USD", ChangeKind.RESTATEMENT),
        ("100", "99", "USD", ChangeKind.RESTATEMENT),
        ("11.93", "1.19", "USD/shares", ChangeKind.SPLIT_ADJUSTMENT),
        ("16.80", "1.68", "USD/shares", ChangeKind.SPLIT_ADJUSTMENT),
        ("2.46", "0.61", "USD/shares", ChangeKind.RESTATEMENT),  # 4.03x: edgar-pit agrees
        ("100", "300", "shares", ChangeKind.SPLIT_ADJUSTMENT),
        ("1.00", "4.00", "USD/shares", ChangeKind.SPLIT_ADJUSTMENT),  # reverse split
        ("100", "1000", "USD", ChangeKind.RESTATEMENT),  # not per share: no split
        ("4.95", "0.50", "USD/shares", ChangeKind.RESTATEMENT),  # 9.9x: outside 0.5%
        ("0", "5", "USD", ChangeKind.REVISION),  # first value zero, as edgar-pit
    ],
)
def test_kinds(first: str, second: str, unit: str, kind: ChangeKind) -> None:
    hist = build_history([row(first, 0, unit), row(second, 1, unit)])
    assert [v.kind for v in hist.versions] == [ChangeKind.FIRST, kind]


def test_later_versions_compare_with_the_first() -> None:
    hist = build_history([row("100", 0), row("100.4", 1), row("100.8", 2)])
    # 100.8 is 0.4% above 100.4 but 0.8% above the first value: a restatement.
    assert hist.versions[2].kind is ChangeKind.RESTATEMENT


def test_repeated_value_is_one_version() -> None:
    hist = build_history([row("5", 0), row("5", 1)])
    assert len(hist.versions) == 1
    assert len(hist.versions[0].rows) == 2


def test_suspect_factor_and_sign() -> None:
    assert is_suspect_pair(D("11200000000"), D("11200000"))
    assert is_suspect_pair(D("1"), D("-1"))
    assert is_suspect_pair(D("5"), D("5000000"))
    assert not is_suspect_pair(D("100"), D("120"))


def test_suspect_majority_keeps_the_better_supported_value() -> None:
    hist = build_history([row("11200", 0), row("11200", 1), row("11.2", 2)])
    assert [v.suspect for v in hist.versions] == [False, True]


def test_suspect_tie_marks_both() -> None:
    hist = build_history([row("1", 0), row("-1", 1)])
    assert all(v.suspect for v in hist.versions)
    assert hist.usable == []


def test_near_whole_factor() -> None:
    assert near_whole_factor(D("11.93"), D("1.19")) is not None
    assert near_whole_factor(D("10"), D("10")) is None
    assert near_whole_factor(D("10"), D("-1")) is None
