"""Tolerance of a written number (docs/DESIGN.md, "Matching rules", Tolerance).

A value written with d significant digits matches a fact when the difference is at most half
a unit of its last written digit plus 0.1% of the fact. Percentages match within 0.1 point
or half a unit of the last written digit, whichever is larger.

If the owner takes H15, this body is replaced by the owner's own; its tests stay.
"""

from __future__ import annotations

from decimal import Decimal

RELATIVE = Decimal("0.001")
PERCENT_POINTS = Decimal("0.1")
HALF = Decimal("0.5")


def last_digit_unit(written: str) -> Decimal:
    """The value of one unit in the last significant written digit.

    '11.93' -> 0.01; '33.0' -> 0.1; '702' -> 1. Trailing zeros of a whole number are not
    taken as significant, because a writer who rounds 702 to two digits writes '700':
    '700' -> 100, '33,000' -> 1,000, '0' -> 1.
    """
    text = written.strip().replace(",", "").replace("_", "").lstrip("+-$")
    if not text or not any(ch.isdigit() for ch in text):
        raise ValueError(f"no digits in {written!r}")
    if "." in text:
        decimals = len(text.split(".", 1)[1])
        return Decimal(1).scaleb(-decimals)
    digits = text.lstrip("0") or "0"
    if digits == "0":
        return Decimal(1)
    zeros = len(digits) - len(digits.rstrip("0"))
    return Decimal(1).scaleb(zeros)


def level_tolerance(written: str, scale: Decimal, fact: Decimal) -> Decimal:
    """Absolute tolerance, in the fact's own unit, for a level written at ``scale``."""
    return HALF * last_digit_unit(written) * scale + RELATIVE * abs(fact)


def level_matches(value: Decimal, written: str, scale: Decimal, fact: Decimal) -> bool:
    """Does ``value`` (as written, before scale) match the fact?"""
    return abs(value * scale - fact) <= level_tolerance(written, scale, fact)


def percent_tolerance(written: str) -> Decimal:
    return max(PERCENT_POINTS, HALF * last_digit_unit(written))


def percent_matches(value: Decimal, written: str, fact_percent: Decimal) -> bool:
    """Does a percentage (in points, e.g. 29.7) match a computed percentage?"""
    return abs(value - fact_percent) <= percent_tolerance(written)
