"""T101 and T102: the facts layer and the as-of rule on synthetic SEC-format fixtures."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from addsup.facts.concepts import ALL_TAGS, METRICS
from addsup.facts.model import parse_as_of
from addsup.facts.periods import FiscalCalendar, PeriodSpec, heuristic_label, parse_period
from addsup.facts.sec import FactStore, parse_header_acceptance
from addsup.facts.snapshot import CompanyIndex

START = datetime(2022, 1, 1, tzinfo=UTC)


@settings(max_examples=200, deadline=None)
@given(
    cik=st.sampled_from([1001, 1002, 1003]),
    offset_hours=st.integers(min_value=0, max_value=24 * 365 * 4),
)
def test_no_row_after_as_of(
    fixture_store: tuple[FactStore, CompanyIndex], cik: int, offset_hours: int
) -> None:
    store, _ = fixture_store
    as_of = START + timedelta(hours=offset_hours)
    rows = store.facts(cik, None, as_of)
    assert all(r.visible_at <= as_of for r in rows)
    # And nothing visible is left out.
    everything = store.facts(cik, None, None)
    assert len(rows) == sum(1 for r in everything if r.visible_at <= as_of)


def test_rows_ordered_first_filed_first(fixture_store: tuple[FactStore, CompanyIndex]) -> None:
    store, _ = fixture_store
    rows = store.facts(1001, ["Revenues"], None)
    assert [r.visible_at for r in rows] == sorted(r.visible_at for r in rows)


def test_acceptance_is_imputed_conservatively(
    fixture_store: tuple[FactStore, CompanyIndex],
) -> None:
    store, _ = fixture_store
    row = store.facts(1001, ["Revenues"], None)[0]
    assert row.accepted_source == "imputed"
    # Filed 2023-03-03: visible at the end of that day in New York (04:59:59 UTC next day).
    assert row.visible_at == datetime(2023, 3, 4, 4, 59, 59, tzinfo=UTC)


def test_header_acceptance_is_new_york_time() -> None:
    header = "<ACCEPTANCE-DATETIME>20240221163216\n<TYPE>10-K"
    assert parse_header_acceptance(header) == datetime(2024, 2, 21, 21, 32, 16, tzinfo=UTC)


def test_as_of_date_means_end_of_day_in_new_york() -> None:
    assert parse_as_of("2024-03-01") == datetime(2024, 3, 2, 4, 59, 59, tzinfo=UTC)


def test_fiscal_calendar_from_10k(fixture_store: tuple[FactStore, CompanyIndex]) -> None:
    store, _ = fixture_store
    cal = FiscalCalendar.from_rows(store.facts(1001))
    assert cal.year_end(2024).isoformat() == "2024-01-28"  # type: ignore[union-attr]
    jan = FiscalCalendar.from_rows(store.facts(1003))
    assert jan.year_end(2024).isoformat() == "2025-01-04"  # type: ignore[union-attr]


def test_heuristic_label_for_early_january() -> None:
    from datetime import date

    assert heuristic_label(date(2025, 1, 4)) == 2024
    assert heuristic_label(date(2024, 1, 28)) == 2024
    assert heuristic_label(date(2024, 12, 31)) == 2024


def test_parse_period_forms() -> None:
    assert parse_period("FY2024") == PeriodSpec(2024)
    assert parse_period("fiscal 2024") == PeriodSpec(2024)
    assert parse_period("Q3 FY2025") == PeriodSpec(2025, 3)
    assert parse_period("FY25 Q3") == PeriodSpec(2025, 3)
    assert parse_period("2023") == PeriodSpec(2023)


def test_company_index(fixture_store: tuple[FactStore, CompanyIndex]) -> None:
    _, companies = fixture_store
    assert companies.resolve("exmp") is not None
    assert companies.resolve("1002") is not None
    assert companies.resolve("CIK0000001003") is not None
    assert companies.resolve("nope") is None


def test_ten_metrics_with_tags() -> None:
    assert len(METRICS) == 10
    assert all(m.tags for m in METRICS.values())
    assert "EarningsPerShareDiluted" in ALL_TAGS
    # Never derive a fourth quarter for per-share values or share counts.
    assert not METRICS["eps_diluted"].additive
    assert not METRICS["shares_outstanding"].additive
