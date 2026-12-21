"""T407: the build story lists every decision the owner's record lists, and no others."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _rows(text: str) -> list[tuple[str, str]]:
    return re.findall(r"^\| (\d{4}-\d{2}-\d{2}) \| ([^|]+?) \|", text, re.M)


def test_every_decision_is_listed_and_nothing_more() -> None:
    decisions = _rows((ROOT / "docs" / "DECISIONS.md").read_text())
    told = _rows((ROOT / "docs" / "HOW_THIS_WAS_BUILT.md").read_text())
    assert decisions and told == decisions
