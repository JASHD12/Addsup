"""T107: the CLI on the demo data (the plan's verification lines, on invented companies)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from addsup.cli import main


def test_history_both_versions(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["history", "EXMP", "eps_diluted", "FY2024", "--snapshot", "demo"]) == 0
    out = capsys.readouterr().out
    assert "16.8" in out and "1.68" in out and "split_adjustment" in out
    assert "0001001-24-000012" in out and "0001001-25-000011" in out and "accepted" in out


def test_history_before_first_filing(capsys: pytest.CaptureFixture[str]) -> None:
    main(
        ["history", "EXMP", "eps_diluted", "FY2024", "--snapshot", "demo", "--as-of", "2023-06-01"]
    )
    assert "nothing was filed yet" in capsys.readouterr().out


def test_verify_true_and_false(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "verify",
            "--snapshot",
            "demo",
            "--json",
            "EXMP revenue was $33.12 billion in fiscal 2025 and net income was "
            "$4.9 billion in fiscal 2025.",
        ]
    )
    report = json.loads(capsys.readouterr().out)
    statuses = [v["status"] for v in report["verdicts"]]
    assert statuses == ["verified", "contradicted"]
    assert all(v["fact"]["url"].startswith("https://www.sec.gov/") for v in report["verdicts"])
    assert code == 1


def test_verify_pre_split_value(capsys: pytest.CaptureFixture[str]) -> None:
    main(["verify", "--snapshot", "demo", "--json", "EXMP diluted EPS for fiscal 2024 was $16.80."])
    v = json.loads(capsys.readouterr().out)["verdicts"][0]
    assert (v["status"], v["basis"]) == ("verified", "first_reported")


def test_verify_claims_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "figures.json"
    f.write_text(
        json.dumps([{"metric": "revenue", "period": "FY2025", "value": "33.1", "scale": "billion"}])
    )
    assert main(["verify-claims", str(f), "--company", "EXMP", "--snapshot", "demo"]) == 0
    assert "verified" in capsys.readouterr().out


def test_markdown(capsys: pytest.CaptureFixture[str]) -> None:
    main(
        [
            "verify",
            "--snapshot",
            "demo",
            "--markdown",
            "EXMP revenue was $33.12 billion in fiscal 2025.",
        ]
    )
    assert "| OK |" in capsys.readouterr().out


def test_missing_snapshot(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["facts", "EXMP", "FY2025", "--snapshot", str(tmp_path / "none")]) == 2
