"""T403: the site data builder. Demo data is labelled; real snapshots need a record (rule 4)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "build_site_data", ROOT / "scripts" / "build_site_data.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_real_snapshot_needs_a_record(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as e:
        _load().main(["--snapshot", str(tmp_path / "snap"), "--out", str(tmp_path / "out")])
    assert e.value.code == 2
    assert not (tmp_path / "out").exists()


def test_demo_data_is_labelled(tmp_path: Path) -> None:
    assert _load().main(["--out", str(tmp_path)]) == 0
    first = json.loads((tmp_path / "first_screen.json").read_text())
    assert "Invented" in json.dumps(first)
    assert len(first["values"]) == 2
    companies = json.loads((tmp_path / "companies.json").read_text())
    assert companies["note"]
    for t in [c["ticker"] for c in companies["companies"]]:
        assert (tmp_path / "facts" / f"{t}.json").exists()
    assert json.loads((tmp_path / "studies.json").read_text())["studies"] == []


def test_committed_site_data_matches_the_builder(tmp_path: Path) -> None:
    _load().main(["--out", str(tmp_path)])
    for f in ["first_screen.json", "companies.json", "facts/EXMP.json"]:
        assert (tmp_path / f).read_text() == (ROOT / "web" / "data" / f).read_text(), f
