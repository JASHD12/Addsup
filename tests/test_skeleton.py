"""T002: the skeleton installs, imports and keeps its promises about the repository."""

from __future__ import annotations

from pathlib import Path

import pytest

import addsup
from addsup.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_a_string() -> None:
    assert isinstance(addsup.__version__, str)


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "addsup" in capsys.readouterr().out


@pytest.mark.parametrize(
    "name", ["AGENTS.md", "TASKS.md", "HUMAN_TODO.md", "THIRD_PARTY.md", "LICENSE"]
)
def test_required_files_exist(name: str) -> None:
    assert (ROOT / name).is_file()


def test_ci_uses_no_secrets() -> None:
    """Rule 7 and T002: the test workflow runs without any secret."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "secrets." not in ci
