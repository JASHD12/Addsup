"""T104: properties of the matching rules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from addsup.facts.concepts import METRICS
from addsup.facts.periods import parse_period
from addsup.facts.sec import FactStore
from addsup.facts.snapshot import CompanyIndex
from addsup.verify.claims import Claim, ClaimUnit, Kind, Scale
from addsup.verify.match import Checker
from addsup.verify.resolve import Resolver
from tests.fixtures.synthetic import build_store

STORE, COMPANIES = build_store()
TICKERS = {1001: "EXMP", 1002: "SMPL", 1003: "JANR"}


def _single_version_facts() -> list[tuple[str, str, str, Decimal]]:
    """(ticker, metric, period, value) for every fact with one usable, non-suspect version."""
    out = []
    for cik, ticker in TICKERS.items():
        resolver = Resolver(STORE, cik, None)
        for metric, label, hist in resolver.all_histories():
            if len(hist.versions) == 1 and not hist.versions[0].suspect:
                # Only facts the checker itself resolves to this history (first tag wins).
                expr = resolver.operand(metric, parse_period(label))
                if expr is not None and expr.histories[0].versions[0].value == (
                    hist.versions[0].value
                ):
                    out.append((ticker, metric.name, label, hist.versions[0].value))
    return out


FACTS = _single_version_facts()


def _write(value: Decimal, digits: int) -> tuple[str, Scale]:
    """Write a value with ``digits`` significant digits at a natural scale."""
    scale = Scale.ONE
    for s in (Scale.BILLION, Scale.MILLION, Scale.THOUSAND):
        if abs(value) >= s.factor:
            scale = s
            break
    scaled = value / scale.factor
    exponent = scaled.adjusted()
    quantum = Decimal(1).scaleb(exponent - digits + 1)
    rounded = scaled.quantize(quantum) if quantum < 1 else scaled.quantize(Decimal(1))
    if quantum >= 1:
        # Round to the significant digits even left of the point, written in full.
        rounded = (scaled / quantum).quantize(Decimal(1)) * quantum
        return format(rounded.normalize(), "f"), scale
    return format(rounded, "f"), scale


def _claim(ticker: str, metric: str, period: str, text: str, scale: Scale) -> Claim:
    return Claim(
        company=ticker,
        metric=metric,
        period=period,
        value=Decimal(text),
        value_text=text,
        scale=scale,
        unit=ClaimUnit(METRICS[metric].unit.value),
    )


def test_there_are_facts() -> None:
    assert len(FACTS) >= 30


@settings(max_examples=300, deadline=None)
@given(fact=st.sampled_from(FACTS), digits=st.integers(min_value=2, max_value=5))
def test_written_with_2_to_5_significant_digits_verifies(
    fact: tuple[str, str, str, Decimal], digits: int
) -> None:
    ticker, metric, period, value = fact
    text, scale = _write(value, digits)
    verdict = Checker(STORE, COMPANIES).check(_claim(ticker, metric, period, text, scale))
    assert verdict.status.value == "verified", (text, scale, verdict.reason)


@settings(max_examples=300, deadline=None)
@given(
    fact=st.sampled_from(FACTS),
    shift=st.one_of(
        st.floats(min_value=0.03, max_value=0.5), st.floats(min_value=-0.5, max_value=-0.03)
    ),
)
def test_moved_beyond_tolerance_is_contradicted(
    fact: tuple[str, str, str, Decimal], shift: float
) -> None:
    ticker, metric, period, value = fact
    moved = value * (1 + Decimal(str(round(shift, 4))))
    text, scale = _write(moved, 4)
    verdict = Checker(STORE, COMPANIES).check(_claim(ticker, metric, period, text, scale))
    assert verdict.status.value == "contradicted", (text, scale, verdict.reason)


CLAIMS = [
    Claim(
        company=t,
        metric=m,
        period=p,
        value=Decimal(_write(v, 4)[0]),
        value_text=_write(v, 4)[0],
        scale=_write(v, 4)[1],
        unit=ClaimUnit(METRICS[m].unit.value),
    )
    for t, m, p, v in FACTS
] + [
    Claim(
        company="EXMP",
        metric="revenue",
        period="FY2024",
        value=Decimal("27.2"),
        value_text="27.2",
        scale=Scale.BILLION,
    ),
    Claim(
        company="EXMP",
        metric="eps_diluted",
        period="FY2024",
        value=Decimal("1.68"),
        value_text="1.68",
        unit=ClaimUnit.USD_PER_SHARE,
    ),
    Claim(
        company="EXMP",
        metric="revenue_growth",
        period="FY2024",
        value=Decimal("30.1"),
        value_text="30.1",
        unit=ClaimUnit.PERCENT,
        kind=Kind.CHANGE_PCT,
    ),
    Claim(
        company="EXMP",
        metric="revenue",
        period="Q4 FY2025",
        value=Decimal("8.62"),
        value_text="8.62",
        scale=Scale.BILLION,
    ),
]


@settings(max_examples=300, deadline=None)
@given(
    claim=st.sampled_from(CLAIMS),
    hours=st.integers(min_value=0, max_value=24 * 365 * 4),
)
def test_verdict_ignores_filings_after_as_of(claim: Claim, hours: int) -> None:
    as_of = datetime(2022, 6, 1, tzinfo=UTC) + timedelta(hours=hours)
    full: tuple[FactStore, CompanyIndex] = (STORE, COMPANIES)
    visible = FactStore(r for cik in STORE.ciks for r in STORE.facts(cik, None, as_of))
    a = Checker(*full).check(claim, as_of=as_of)
    b = Checker(visible, COMPANIES).check(claim, as_of=as_of)
    assert a.model_dump() == b.model_dump()
