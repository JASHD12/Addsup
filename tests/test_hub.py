"""T406: the Hub bundles: records with an intact chain, never dry-run records."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from addsup.records import write_record

ROOT = Path(__file__).resolve().parents[1]


def _bundle() -> ModuleType:
    spec = importlib.util.spec_from_file_location("hub_bundle", ROOT / "scripts/hub_bundle.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _analysis() -> dict[str, object]:
    return {
        "confirmatory": {},
        "arms": {
            "V1": {"answers": 10, "mean_share_points": 6.5},
            "V3": {"answers": 10, "mean_share_points": None},
        },
    }


def test_dataset_bundle(tmp_path: Path) -> None:
    records = tmp_path / "records"
    write_record(records, "analysis", _analysis())
    labels = tmp_path / "labels"
    labels.mkdir()
    (labels / "sheet.csv").write_text("id,label\n")
    out = tmp_path / "out"
    files = _bundle().dataset(records, labels, out)
    assert "records/CHAIN.jsonl" in files and "labels/sheet.csv" in files
    entries = yaml.safe_load((out / "eval_results" / "study1.yaml").read_text())
    assert entries == [
        {
            "dataset": {"id": "jashd12/addsup-records", "task_id": "study1-V1"},
            "value": 6.5,
            "date": entries[0]["date"],
            "source": {"url": entries[0]["source"]["url"], "name": "AddsUp record"},
            "notes": "mean contradicted share of checkable claims, points; arm V1",
        }
    ]
    card = (out / "README.md").read_text()
    assert "{commit}" not in card and "- `records/CHAIN.jsonl`" in card
    assert card.startswith("---\nlicense: mit")


def test_dry_run_records_are_refused(tmp_path: Path) -> None:
    records = tmp_path / "data" / "dryrun" / "records"
    write_record(records, "analysis", _analysis())
    with pytest.raises(SystemExit):
        _bundle().dataset(records, None, tmp_path / "out")


def test_broken_chain_is_refused(tmp_path: Path) -> None:
    records = tmp_path / "records"
    path = write_record(records, "analysis", _analysis())
    path.write_text(path.read_text().replace("6.5", "1.5"))
    with pytest.raises(Exception):  # noqa: B017
        _bundle().dataset(records, None, tmp_path / "out")


def test_model_bundle(tmp_path: Path) -> None:
    model_dir = tmp_path / "m"
    model_dir.mkdir()
    (model_dir / "model.onnx").write_bytes(b"x")
    rec = write_record(
        tmp_path / "records",
        "linker-eval",
        {
            "base_model": "jhu-clsp/ettin-encoder-32m",
            "base_revision": "abc",
            "metrics": {"recall_at_1": 0.8},
        },
    )
    out = tmp_path / "out"
    _bundle().model(model_dir, rec, out)
    card = (out / "README.md").read_text()
    assert "- recall_at_1: 0.8" in card and "ettin-encoder-32m" in card
    entries = yaml.safe_load((out / ".eval_results" / "addsup.yaml").read_text())
    assert entries[0]["dataset"]["task_id"] == "linker-recall_at_1"
