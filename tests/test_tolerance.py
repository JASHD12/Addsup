"""T104: tolerance of written numbers."""

from __future__ import annotations

from decimal import Decimal as D

import pytest

from addsup.verify.tolerance import (
    last_digit_unit,
    level_matches,
    percent_matches,
    percent_tolerance,
)


@pytest.mark.parametrize(
    ("written", "unit"),
    [
        ("11.93", "0.01"),
        ("1.2", "0.1"),
        ("702", "1"),
        ("700", "100"),
        ("33,000", "1000"),
        ("33.0", "0.1"),
        ("0", "1"),
        ("$4.50", "0.01"),
        ("-12", "1"),
        ("0.05", "0.01"),
    ],
)
def test_last_digit_unit(written: str, unit: str) -> None:
    assert last_digit_unit(written) == D(unit)


def test_no_digits_is_an_error() -> None:
    with pytest.raises(ValueError):
        last_digit_unit("n/a")


def test_level_half_unit_plus_relative() -> None:
    # 33.12bn written as 33.1bn: 20m off, allowed 50m + 33.12m.
    assert level_matches(D("33.1"), "33.1", D(10**9), D(33_120_000_000))
    # 33.16bn: 40m off, allowed 5m + 33.12m.
    assert not level_matches(D("33.16"), "33.16", D(10**9), D(33_120_000_000))


def test_percent_tolerance_floor_is_a_tenth_of_a_point() -> None:
    assert percent_tolerance("15.10") == D("0.1")
    assert percent_tolerance("15") == D("0.5")
    assert percent_matches(D("15.1"), "15.1", D("15.0966"))
    assert not percent_matches(D("15.2"), "15.2", D("15.0966"))
