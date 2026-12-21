"""T108, T109, T111 on the demo data and small synthetic inputs."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from addsup.service import Service
from addsup.stats import cluster_bootstrap, holm, mcnemar_exact, wilson
from study.labels import make_sheet, reveal
from study.outside import PitRow, compare_edgar_pit, compare_filing_evidence
from study.seeded import (
    KINDS,
    build,
    companies_of,
    crossfoot_checker,
    evaluate,
    numaudit_checker,
    our_checker,
)


@pytest.fixture(scope="module")
def demo() -> Service:
    return Service.load("demo")


def test_seeded_set(demo: Service) -> None:
    items = build(demo, companies_of(demo.companies), n=60)
    assert len(items) == 60 and sum(i.changed for i in items) == 30
    assert {i.kind for i in items if i.changed} == set(KINDS)
    res = evaluate(
        items,
        {
            "addsup": our_checker(demo),
            "crossfoot": crossfoot_checker(demo),
            "numaudit": numaudit_checker(demo),
        },
    )
    assert res["addsup"]["false_alarm"]["k"] == 0
    assert res["addsup"]["detection"]["rate"] >= 0.9
    assert 0 <= res["crossfoot"]["detection"]["low"] <= res["crossfoot"]["detection"]["high"]


def test_stats() -> None:
    lo, hi = wilson(90, 100)
    assert 0.82 < lo < 0.9 < hi < 0.95
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj["a"]["reject"] and not adj["b"]["reject"]
    assert mcnemar_exact(0, 10) < 0.01 and mcnemar_exact(5, 5) == 1.0
    point, lo2, hi2 = cluster_bootstrap({"x": [1.0, 0.0], "y": [1.0], "z": [0.0]}, resamples=500)
    assert lo2 <= point <= hi2


def test_labelling_sheet_hides_verdicts(tmp_path: Path) -> None:
    rows = [
        {
            "id": f"c{i}",
            "company": "EXMP",
            "metric": "revenue",
            "period": "FY2025",
            "written": "1",
            "sentence": "s",
            "status": "contradicted" if i % 2 else "verified",
            "reason": "value_mismatch",
            "filing_url": "u",
        }
        for i in range(20)
    ]
    make_sheet(rows, tmp_path, n=10, seed=1)
    sheet = (tmp_path / "sheet.csv").read_text()
    assert "contradicted" not in sheet and "verified" not in sheet
    with pytest.raises(ValueError):
        reveal(tmp_path)
    lines = sheet.splitlines()
    table = list(csv.DictReader(lines[1:]))
    for r in table:
        r["label"] = "wrong"
    with (tmp_path / "sheet.csv").open("w", newline="") as fh:
        fh.write(lines[0] + "\n")
        w = csv.DictWriter(fh, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    out = reveal(tmp_path)
    assert out["contradicted_correct"] == out["contradicted_labelled"] == 5


def test_edgar_pit_agreement(demo: Service) -> None:
    pit = [
        PitRow(1001, "revenue", r.start, r.end, r.accn, r.visible_at, r.val)
        for r in demo.store.facts(1001, ["Revenues"])
    ]
    out = compare_edgar_pit(demo.store, pit, [1001], n=30)
    assert out["disagree"] == 0 and out["agree"] > 0


def test_filing_evidence_agreement(demo: Service) -> None:
    q = {
        "id": "FE-1",
        "accession": "0001001-25-000011",
        "gold": {
            "status": "found",
            "concept": "us-gaap:Revenues",
            "value": 33120000000.0,
            "negative": False,
            "dims": {},
            "period": {"start": "2024-01-29", "end": "2025-01-26", "instant": None},
        },
    }
    bad = json.loads(json.dumps(q))
    bad["gold"]["value"] = 1.0
    out = compare_filing_evidence(demo.store, [q, bad])
    assert (out["agree"], out["disagree"]) == (1, 1)
    assert datetime.now(UTC)


def test_gate_needs_labels_and_passes_on_them(tmp_path: Path) -> None:
    from addsup.records import write_record
    from study.gate import gate

    out = gate(tmp_path)
    assert not out["passed"] and "labels" in out["missing"]
    write_record(tmp_path, "labels", {"gate_90": False, "low": 0.85, "contradicted_labelled": 40})
    assert not gate(tmp_path)["passed"]
    write_record(tmp_path, "labels", {"gate_90": True, "low": 0.93, "contradicted_labelled": 60})
    write_record(tmp_path, "agreement", {"disagreements": [{"decision": None}, {"decision": "x"}]})
    out = gate(tmp_path)
    assert out["passed"] and out["referee_disagreements_undecided"] == 1
