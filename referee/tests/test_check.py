"""Checker rules on SYNTHETIC data (see synth.py)."""

from __future__ import annotations

from typing import Any

import pytest

from referee.check import Referee, check_record, parse_as_of

LATE = parse_as_of("2026-06-01")


def run(ref: Referee, as_of: str = "2026-06-01", **claim: Any) -> dict[str, object]:
    base: dict[str, Any] = {
        "id": "c1",
        "company": "ALPHA",
        "metric": "revenue",
        "period": "FY2024",
        "unit": "USD",
        "scale": "million",
        "kind": "level",
        "basis": None,
    }
    base.update(claim)
    return check_record(ref, base, parse_as_of(as_of)).to_dict()


def brief(v: dict[str, object]) -> tuple[object, object, object]:
    return v["status"], v["reason"], v["basis"]


# -- restated revenue


def test_restated_revenue_both_versions_verify(ref: Referee) -> None:
    first = run(ref, period="FY2023", value="1,000")
    assert brief(first) == ("verified", "match", "first_reported")
    assert first["adsh"] == "9000001-24-000001"
    assert first["expected"] == 1_000_000_000
    restated = run(ref, period="FY2023", value="1,020")
    assert brief(restated) == ("verified", "match", "restated")
    assert restated["adsh"] == "9000001-25-000001"


def test_fixed_basis_matching_other_version_is_wrong_basis(ref: Referee) -> None:
    v = run(ref, period="FY2023", value="1,000", basis="restated")
    assert brief(v) == ("contradicted", "wrong_basis", "restated")
    assert v["expected"] == 1_020_000_000


def test_before_restatement_only_version(ref: Referee) -> None:
    v = run(ref, as_of="2024-12-31", period="FY2023", value="1,000")
    assert brief(v) == ("verified", "match", "only_version")


def test_value_mismatch_and_tolerance(ref: Referee) -> None:
    assert run(ref, period="FY2023", value="1,050")["reason"] == "value_mismatch"
    # "1.0 billion" allows 0.05bn + 0.1%: matches both versions, latest named
    v = run(ref, period="FY2023", value="1.0", scale="billion")
    assert brief(v) == ("verified", "match", "restated")
    # 1,001.5m is 1.5m off 1,000m: more than 0.5m + 1.0m
    assert run(ref, period="FY2023", value="1,001.6", basis="first_reported")["status"] == (
        "contradicted"
    )


# -- split


def test_ten_for_one_split_in_eps(ref: Referee) -> None:
    eps = {"metric": "eps_diluted", "unit": "USD/shares", "scale": "one", "period": "FY2023"}
    first = run(ref, value="11.93", **eps)
    assert brief(first) == ("verified", "match", "first_reported")
    split = run(ref, value="1.19", **eps)
    assert brief(split) == ("verified", "match", "restated")
    assert "split-adjusted" in str(split["fact"])
    assert brief(run(ref, value="11.93", basis="restated", **eps)) == (
        "contradicted",
        "wrong_basis",
        "restated",
    )


# -- fourth quarter


def test_fourth_quarter_is_year_minus_nine_months(ref: Referee) -> None:
    v = run(ref, period="Q4 FY2024", value="310", as_of="2025-06-01")
    assert brief(v) == ("verified", "match", "only_version")
    assert v["expected"] == 310_000_000


def test_fourth_quarter_after_restatement_uses_one_basis(ref: Referee) -> None:
    # year restated to 1,150 later: 1,150 - 790 = 360 (restated); 1,100 - 790 = 310 (first)
    assert brief(run(ref, period="Q4 FY2024", value="360")) == ("verified", "match", "restated")
    assert brief(run(ref, period="Q4 FY2024", value="310")) == (
        "verified",
        "match",
        "first_reported",
    )


def test_no_fourth_quarter_derivation_for_eps(ref: Referee) -> None:
    v = run(ref, period="Q4 FY2024", value="0.35", metric="eps_diluted", unit="USD/shares")
    assert brief(v) == ("not_checkable", "no_fact", None)


def test_quarter_resolves_by_fiscal_calendar(ref: Referee) -> None:
    assert run(ref, period="Q3 FY2024", value="270")["status"] == "verified"
    assert run(ref, period="Q1 FY2024", value="250")["status"] == "verified"
    assert run(ref, period="Q2 FY2024", value="260")["reason"] == "no_fact"


# -- suspect values


def test_suspect_value_never_contradicts(ref: Referee) -> None:
    assets = {"company": "BETA", "metric": "total_assets", "period": "FY2024"}
    v = run(ref, as_of="2025-06-01", value="8,000", **assets)
    assert brief(v) == ("not_checkable", "suspect_fact", None)
    assert run(ref, as_of="2025-06-01", value="7,000", **assets)["status"] == "verified"


def test_suspect_minority_version_is_set_aside(ref: Referee) -> None:
    assets = {"company": "BETA", "metric": "total_assets", "period": "FY2024"}
    v = run(ref, value="8,000", **assets)
    assert brief(v)[:2] == ("contradicted", "value_mismatch")
    assert v["expected"] == 7_000_000_000


# -- as-of


def test_as_of_cut(ref: Referee) -> None:
    claim = {"period": "FY2024", "value": "1,100"}
    assert run(ref, as_of="2025-01-15", **claim)["reason"] == "not_yet_filed"
    # 10-K accepted 2025-02-14 16:05 New York time
    assert run(ref, as_of="2025-02-14T12:00:00", **claim)["reason"] == "not_yet_filed"
    assert run(ref, as_of="2025-02-14T16:05:00", **claim)["status"] == "verified"
    assert run(ref, as_of="2025-02-14T21:10:00+00:00", **claim)["status"] == "verified"
    assert run(ref, as_of="2025-02-14", **claim)["status"] == "verified"
    assert run(ref, as_of="2025-02-14", period="FY2026", value="1")["reason"] == "not_yet_filed"


# -- derived values


def growth(ref: Referee, value: str, basis: str | None = None) -> dict[str, object]:
    return run(
        ref, metric="revenue_growth", kind="change_pct", unit="percent", scale="one",
        value=value, basis=basis,
    )  # fmt: skip


def test_growth_on_one_basis(ref: Referee) -> None:
    v = growth(ref, "10.0")  # 1,100 / 1,000
    assert brief(v) == ("verified", "match", "first_reported")
    assert brief(growth(ref, "12.7")) == ("verified", "match", "restated")  # 1,150 / 1,020


def test_growth_with_mixed_basis(ref: Referee) -> None:
    v = growth(ref, "7.8")  # 1,100 first reported against 1,020 restated
    assert brief(v) == ("contradicted", "mixed_basis", "restated")
    assert v["expected"] == pytest.approx(12.745098, abs=1e-5)


def test_growth_wrong_basis(ref: Referee) -> None:
    v = growth(ref, "12.7", basis="first_reported")
    assert brief(v) == ("contradicted", "wrong_basis", "first_reported")
    assert v["expected"] == pytest.approx(10.0)


def test_margin_and_missing_operand(ref: Referee) -> None:
    margin = {"kind": "ratio", "unit": "percent", "scale": "one"}
    assert run(ref, metric="net_margin", value="12", as_of="2025-06-01", **margin)["status"] == (
        "verified"
    )
    v = run(ref, metric="operating_margin", period="FY2023", value="18", **margin)
    assert brief(v) == ("not_checkable", "operand_missing", None)
    assert run(ref, metric="net_margin", value="12", kind="level")["reason"] == "unit_mismatch"


# -- wrong place


def test_value_of_other_fact(ref: Referee) -> None:
    v = run(ref, value="132")  # FY2024 net income, written as revenue
    assert brief(v)[:2] == ("contradicted", "value_of_other_fact")
    other = v["other_fact"]
    assert isinstance(other, dict) and other["metric"] == "net_income"
    v = run(ref, value="900")  # FY2022 revenue: another period
    assert v["reason"] == "value_of_other_fact"
    v = run(ref, value="1,150", scale="thousand")  # another scale
    assert v["reason"] == "value_of_other_fact"
    assert isinstance(v["other_fact"], dict) and v["other_fact"]["scale"] == "million"


# -- fiscal years and companies


def test_fiscal_year_by_company_year_end(ref: Referee) -> None:
    claim = {"company": "9000003", "as_of": "2025-06-01"}
    assert run(ref, value="500", **claim)["status"] == "verified"
    assert run(ref, value="450", period="FY2023", **claim)["status"] == "verified"
    g = run(
        ref, metric="revenue_growth", kind="change_pct", unit="percent", scale="one",
        value="11.1", **claim,
    )  # fmt: skip
    assert g["status"] == "verified"
    shares = run(
        ref, metric="shares_outstanding", unit="shares", scale="one", value="12,345,678", **claim
    )
    assert shares["status"] == "verified"


def test_not_checkable_inputs(ref: Referee) -> None:
    assert run(ref, company="NOPE", value="1")["reason"] == "unknown_company"
    assert run(ref, company="CIK0000000123", value="1")["reason"] == "unknown_company"
    assert run(ref, company="9000009", value="1")["reason"] == "unknown_company"  # 8-K only
    assert run(ref, metric="ebitda", value="1")["reason"] == "unknown_metric"
    assert run(ref, period="2024", value="1")["reason"] == "bad_period"
    assert run(ref, unit="shares", value="1")["reason"] == "unit_mismatch"
    assert run(ref, value="abc")["reason"] == "bad_claim"
    assert check_record(ref, {"id": "x"}, LATE).reason == "bad_claim"
