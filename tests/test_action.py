"""T411: the GitHub Action checks Markdown files against a pinned snapshot."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from addsup import action

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "action" / "report.md"


def test_directives_and_markup() -> None:
    text = "<!-- addsup: company=EXMP period=FY2024 -->\n```\n$5\n```\n"
    assert action.directives(text) == {"company": "EXMP", "period": "FY2024"}
    stripped = action.strip_markup(text)
    assert "$5" not in stripped and "EXMP" not in stripped
    assert len(stripped) == len(text) and stripped.count("\n") == text.count("\n")


@pytest.mark.parametrize(
    ("fail_on", "code"), [("never", 0), ("contradicted", 1), ("not-checkable", 1)]
)
def test_exit_code_follows_setting(
    fail_on: str, code: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(out))
    assert action.main(["--files", str(FIXTURE), "--fail-on", fail_on]) == code
    text = out.read_text()
    assert "1 verified, 1 contradicted" in text
    assert "5 billion" not in text


def test_annotation_points_at_the_line(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "s.md"))
    action.main(["--files", str(FIXTURE)])
    errors = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("::error")]
    assert len(errors) == 1
    assert ",line=7," in errors[0] and "$1 billion" in errors[0]


def test_clean_file_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    f = tmp_path / "ok.md"
    f.write_text("EXMP's diluted EPS for fiscal 2024 was $16.80.\n")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "s.md"))
    assert action.main(["--files", str(f), "--fail-on", "not-checkable"]) == 0


def test_action_yml_passes_inputs_through_env() -> None:
    spec = yaml.safe_load((ROOT / "action" / "action.yml").read_text())
    assert spec["runs"]["using"] == "composite"
    assert set(spec["inputs"]) >= {"files", "snapshot", "fail-on"}
    for step in spec["runs"]["steps"]:
        # inputs reach the shell only through env, never pasted into the script
        assert "${{" not in step.get("run", "")
