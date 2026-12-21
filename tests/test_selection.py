"""T005 and T102 on the synthetic fixtures."""

from __future__ import annotations

from pathlib import Path

from addsup.facts.coverage import company_coverage, last_complete_year
from addsup.facts.sec import FactStore
from addsup.facts.snapshot import CompanyIndex
from study.select_companies import read_companies, select, write


def test_coverage(fixture_store: tuple[FactStore, CompanyIndex]) -> None:
    store, _ = fixture_store
    assert last_complete_year(store, 1001, None) == 2025
    cov = company_coverage(store, 1001)
    assert cov.tags["revenue"][2025] == "Revenues"
    smpl = company_coverage(store, 1002)
    assert not smpl.complete()
    assert any("total_liabilities" in m for m in smpl.missing())


def test_selection_is_reproducible(
    fixture_store: tuple[FactStore, CompanyIndex], tmp_path: Path
) -> None:
    store, companies = fixture_store
    a, train_a, excl = select(store, companies, None, n=2, n_dev=1, seed=7)
    b, train_b, _ = select(store, companies, None, n=2, n_dev=1, seed=7)
    assert a == b and train_a == train_b
    # Only EXMP has all ten metrics for three years in the fixtures.
    assert [s.ticker for s in a] == [] or all(s.cik not in train_a for s in a)
    assert 1002 in excl
    write(a, train_a, tmp_path)
    rows = read_companies(tmp_path / "companies.csv")
    assert len(rows) == len(a)
