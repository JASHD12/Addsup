from __future__ import annotations

import json
from pathlib import Path

import pytest

from addsup.service import Service
from study.agreement import Outcome, cohen_kappa, compare, main_outcomes, outcomes, render


def test_compare_counts_and_lists_disagreements() -> None:
    main = {
        "a": Outcome("a", "verified", "match", "only_version"),
        "b": Outcome("b", "contradicted", "value_mismatch"),
        "c": Outcome("c", "not_checkable", "no_fact"),
        "d": Outcome("d", "contradicted", "wrong_basis"),
    }
    ref = {
        "a": Outcome("a", "verified", "match", "only_version"),
        "b": Outcome("b", "contradicted", "value_of_other_fact"),
        "c": Outcome("c", "verified", "match"),
        "e": Outcome("e", "verified", "match"),
    }
    a = compare(main, ref)
    assert a.paired == 3
    assert a.same_status == 2
    assert a.same_reason == 1
    assert [d["id"] for d in a.disagreements] == ["b", "c"]
    assert a.only_main == ["d"] and a.only_referee == ["e"]
    assert a.table["not_checkable"]["verified"] == 1
    assert "disagreements for T309: 2" in render(a)


def test_kappa() -> None:
    assert cohen_kappa([]) is None
    assert cohen_kappa([("v", "v"), ("c", "c")]) == 1.0
    assert cohen_kappa([("v", "c"), ("c", "v")]) == pytest.approx(-1.0)
    assert cohen_kappa([("v", "v"), ("v", "v")]) == 1.0


def test_duplicate_ids_rejected() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        outcomes([{"id": 1, "status": "verified", "reason": "match"}] * 2)


def test_main_outcomes_on_demo(tmp_path: Path) -> None:
    service = Service.load("demo")
    rows = [
        {"id": "x1", "company": "EXMP", "metric": "nope", "period": "FY2024", "value": "1"},
        {"id": "x2", "company": "ZZZZ", "metric": "revenue", "period": "FY2024", "value": "1"},
    ]
    got = main_outcomes(service, rows, None)
    assert got["x1"].reason == "unknown_metric"
    assert got["x2"].reason == "unknown_company"
    ref_file = tmp_path / "ref.jsonl"
    ref_file.write_text(
        "\n".join(
            json.dumps({"id": i, "status": "not_checkable", "reason": r})
            for i, r in [("x1", "unknown_metric"), ("x2", "unknown_company")]
        )
    )
    from study.agreement import read_jsonl

    a = compare(got, outcomes(read_jsonl(ref_file)))
    assert a.same_reason == 2 and not a.disagreements
