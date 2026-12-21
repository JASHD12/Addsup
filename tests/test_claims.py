"""T103: Claim and Verdict models and their JSON schema."""

from __future__ import annotations

import json
from decimal import Decimal

from addsup.verify.claims import Claim, Reason, Scale, Status, Verdict, schema_json


def test_schema_has_both_models() -> None:
    data = json.loads(schema_json())
    assert set(data) == {"Claim", "Verdict"}
    assert "basis" in data["Claim"]["properties"]
    assert "other_fact" in data["Verdict"]["properties"]


def test_claim_round_trip() -> None:
    c = Claim(
        company="EXMP",
        metric="revenue",
        period="FY2024",
        value=Decimal("27.83"),
        value_text="27.83",
        scale=Scale.BILLION,
    )
    again = Claim.model_validate_json(c.model_dump_json())
    assert again == c
    assert c.absolute == Decimal("27830000000")


def test_verdict_codes() -> None:
    v = Verdict(
        claim=Claim(company="X", metric="revenue", period="FY2024", value=Decimal(1)),
        status=Status.NOT_CHECKABLE,
        reason=Reason.UNKNOWN_COMPANY,
    )
    assert v.status.value == "not_checkable"
    assert {r.value for r in Reason} >= {"wrong_basis", "mixed_basis", "value_of_other_fact"}
