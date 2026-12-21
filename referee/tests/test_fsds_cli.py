"""Loader and command line on SYNTHETIC data (see synth.py)."""

from __future__ import annotations

import ast
import json
import zipfile
from pathlib import Path

import pytest

from referee.cli import main
from referee.fsds import Dataset, load


def test_loader_filters_rows(dataset: Dataset) -> None:
    assert "9000009-25-000001" not in dataset.subs  # 8-K
    alpha_rev_2023 = [
        n.value
        for n in dataset.nums
        if n.adsh == "9000001-24-000001" and n.tag == "Revenues" and n.ddate.year == 2023
    ]
    assert alpha_rev_2023 == [1_000_000_000]  # segment, co-registrant and custom rows dropped
    sub = dataset.subs["9000001-25-000001"]
    assert (sub.fy, sub.fp, sub.fye, str(sub.accepted)) == (
        2024,
        "FY",
        "1231",
        "2025-02-14 16:05:00",
    )


def test_loader_reads_zip(data_dir: Path, tmp_path: Path, dataset: Dataset) -> None:
    zips = tmp_path / "zips"
    zips.mkdir()
    for q in sorted(data_dir.iterdir()):
        with zipfile.ZipFile(zips / f"{q.name}.zip", "w") as zf:
            for name in ("sub.txt", "num.txt"):
                zf.write(q / name, name)
    from_zip = load([zips])
    assert set(from_zip.subs) == set(dataset.subs)
    assert len(from_zip.nums) == len(dataset.nums)


def test_cli(data_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claims = tmp_path / "claims.jsonl"
    tickers = tmp_path / "tickers.json"
    tickers.write_text(json.dumps({"ALPHA": 9000001}))
    rows = [
        {"id": "a", "company": "alpha", "metric": "revenue", "period": "FY2024", "value": "1,100",
         "unit": "USD", "scale": "million", "kind": "level", "basis": None},
        {"id": "b", "company": "OMEGA", "metric": "revenue", "period": "FY2024", "value": "1",
         "unit": "USD", "scale": "million", "kind": "level", "basis": None},
    ]  # fmt: skip
    claims.write_text("\n".join(json.dumps(r) for r in rows) + "\n\nnot json\n")
    args = ["--data", str(data_dir), "--claims", str(claims), "--as-of", "2025-06-01"]
    assert main([*args, "--tickers", str(tickers)]) == 0
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert out[0] == {
        "id": "a",
        "status": "verified",
        "reason": "match",
        "basis": "only_version",
        "expected": 1_100_000_000,
        "adsh": "9000001-25-000001",
        "fact": out[0]["fact"],
        "other_fact": None,
    }
    assert out[1]["reason"] == "unknown_company"
    assert out[2]["reason"] == "bad_claim"


def test_no_imports_of_addsup() -> None:
    root = Path(__file__).resolve().parents[1]
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            assert not any(n.split(".")[0] == "addsup" for n in names), path
