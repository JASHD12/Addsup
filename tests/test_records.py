"""Records and their hash chain (rule 4), and T008's count on the fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from addsup.facts.sec import FactStore
from addsup.facts.snapshot import CompanyIndex
from addsup.records import ChainError, read_record, verify_chain, write_record
from study.restatements import count, flips


def test_chain(tmp_path: Path) -> None:
    a = write_record(tmp_path, "pilot", {"x": 1})
    write_record(tmp_path, "pilot", {"x": 2})
    assert verify_chain(tmp_path) == 2
    assert read_record(a)["data"] == {"x": 1}
    body = json.loads(a.read_text())
    body["data"]["x"] = 9
    a.write_text(json.dumps(body))
    with pytest.raises(ChainError):
        verify_chain(tmp_path)


def test_flips() -> None:
    from decimal import Decimal as D

    assert flips(D("27830000000"), D("27200000000"))
    assert not flips(D("100.0"), D("100.04"))


def test_restatement_count(fixture_store: tuple[FactStore, CompanyIndex]) -> None:
    store, _ = fixture_store
    out = count(store, [1001, 1002, 1003], {1001}, None)
    assert out["facts_with_more_than_one_version"] >= 4
    assert out["by_kind"].get("split_adjustment", 0) >= 2
    assert out["first_screen_example"]["metric"] == "eps_diluted"
    assert out["test_companies_with_restated_or_split"] == 1
    assert out["restated_stratum_confirmatory"] is False
