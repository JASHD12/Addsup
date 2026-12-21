"""T408: the launch pack names records for its numbers and states none of its own."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import ModuleType

from addsup.records import write_record

ROOT = Path(__file__).resolve().parents[1]


def _sheet_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("facts_sheet", ROOT / "scripts/facts_sheet.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_empty_records_give_no_numbers(tmp_path: Path) -> None:
    text = _sheet_module().sheet(tmp_path)
    assert "holds no number" in text and not re.search(r"^- `", text, re.M)


def test_every_number_names_its_record(tmp_path: Path) -> None:
    path = write_record(tmp_path, "refusal", {"table": [{"n": 50, "failed": 0}], "rows": [1]})
    text = _sheet_module().sheet(tmp_path)
    assert f"Record: `{path.as_posix()}`" in text
    assert "- `table[0].n`: 50" in text and "rows" not in text


def test_launch_texts_state_no_measured_numbers() -> None:
    for name in ("DEMO.md", "QA.md"):
        text = (ROOT / "docs" / "launch" / name).read_text()
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        # Allowed: list numbering, durations, counts of designed things, and fiscal years.
        allowed = {"50", "90", "360", "1280", "2024"}
        found = {
            n
            for n in re.findall(r"\b\d+(?:[.,]\d+)?\b", text)
            if n not in allowed and not re.fullmatch(r"\d{1,2}", n)
        }
        assert found == set(), (name, found)
