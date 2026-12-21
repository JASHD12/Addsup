"""T310: the registration-order check on a throwaway git repository."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "check_prereg_order", Path(__file__).parents[1] / "scripts" / "check_prereg_order.py"
)
assert _spec is not None and _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
check = _mod.check


def git(repo: Path, *args: str, date: str | None = None) -> None:
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "PATH": "/usr/bin:/bin:/usr/local/bin",
    }
    if date:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = date
    subprocess.run(["git", *args], cwd=repo, check=True, env=env, capture_output=True)


def record(records: Path, kind: str, created: str) -> None:
    (records / kind).mkdir(parents=True, exist_ok=True)
    (records / kind / f"{created[:10]}-{kind}.json").write_text(json.dumps({"created": created}))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    (tmp_path / "a").write_text("x")
    git(tmp_path, "add", "a")
    git(tmp_path, "commit", "-q", "-m", "prereg", date="2027-01-10T12:00:00+00:00")
    return tmp_path


def test_no_records_pass(repo: Path) -> None:
    assert check(repo, repo / "records") == []


def test_records_without_tag_fail(repo: Path) -> None:
    record(repo / "records", "study1", "2027-01-11T00:00:00+00:00")
    assert "does not" in check(repo, repo / "records")[0]


def test_tag_must_be_older(repo: Path) -> None:
    git(repo, "tag", "prereg-study1")
    record(repo / "records", "study1", "2027-01-11T00:00:00+00:00")
    assert check(repo, repo / "records") == []
    record(repo / "records", "analysis", "2027-01-09T00:00:00+00:00")
    assert "not older" in check(repo, repo / "records")[0]
