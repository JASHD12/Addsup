"""Writing a number the way an analyst would: scale word, digits, unit. Shared by the V6
renderer, the vote's prose repair and the fake model."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from addsup.facts.concepts import DERIVED, METRICS

LABELS = {
    **{name: m.label.lower() for name, m in METRICS.items()},
    **{name: d.label.lower() for name, d in DERIVED.items()},
}
SCALES = (("billion", Decimal(10) ** 9), ("million", Decimal(10) ** 6))


def unit_of(metric: str) -> str:
    return METRICS[metric].unit.value if metric in METRICS else "percent"


def q(x: Decimal, places: int) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def format_value(value: Decimal, metric: str, scale: str | None = None) -> tuple[str, str]:
    """(digits as written, scale word) for a value in base units (percent in points)."""
    unit = unit_of(metric)
    if unit == "percent":
        return f"{q(value, 1)}", "one"
    if unit == "USD/shares":
        return f"{q(value, 2)}", "one"
    factors = dict(SCALES)
    if scale is None:
        scale = next((w for w, f in SCALES if abs(value) >= f), "one")
    if scale == "one":
        return f"{q(value, 0):,}", "one"
    if scale == "thousand":
        return f"{q(value / 1000, 0):,}", "thousand"
    return f"{q(value / factors[scale], 1):,}", scale


def phrase(digits: str, scale: str, metric: str) -> str:
    unit = unit_of(metric)
    word = "" if scale == "one" else f" {scale}"
    neg = digits.startswith("-")
    body = digits.lstrip("-")
    if unit == "percent":
        return f"{digits}%"
    if unit == "USD/shares":
        return f"{'-' if neg else ''}${body} per share"
    if unit == "shares":
        return f"{digits}{word} shares"
    return f"{'-' if neg else ''}${body}{word}"


def sentence(metric: str, period: str, digits: str, scale: str, basis: str | None) -> str:
    label = LABELS.get(metric, metric.replace("_", " "))
    how = {"first_reported": " as first reported", "restated": " as it stands now"}.get(
        basis or "", ""
    )
    return f"{label.capitalize()} for {period}{how} was {phrase(digits, scale, metric)}."
