"""T409: every repair drill still plants a fault that its tests catch."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DRILLS = ROOT / "docs" / "interview" / "drills"
SPEC: list[dict[str, Any]] = yaml.safe_load((DRILLS / "drills.yaml").read_text())


def test_five_drills() -> None:
    assert [d["id"] for d in SPEC] == [1, 2, 3, 4, 5]
    assert {d["name"] for d in SPEC} == {
        "as-of leak",
        "tolerance",
        "fiscal year",
        "basis",
        "token cap",
    }


@pytest.mark.parametrize("drill", SPEC, ids=lambda d: d["name"])
def test_patch_applies_and_its_tests_fail(drill: dict[str, Any], tmp_path: Path) -> None:
    shutil.copytree(ROOT / "src", tmp_path / "src")
    subprocess.run(
        [
            "git",
            "apply",
            "-p1",
            "--unsafe-paths",
            f"--directory={tmp_path}",
            str(DRILLS / drill["patch"]),
        ],
        check=True,
        capture_output=True,
        cwd=tmp_path,
    )
    env = {**os.environ, "PYTHONPATH": str(tmp_path / "src")}
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *drill["tests"]],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 1, run.stdout[-2000:]
    assert "failed" in run.stdout
