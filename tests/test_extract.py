"""T106: number scan, rule binding, figures and the model path (with a fake model)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from addsup.facts.sec import FactStore
from addsup.facts.snapshot import CompanyIndex
from addsup.verify.extract import from_figures, from_text, from_text_rules, scan_numbers

TEXT = (
    "Example Corp (EXMP) reported revenue of $33.12 billion for fiscal 2025, up 21.8% from "
    "$27.2 billion in fiscal 2024. Diluted EPS was $2.01, and the net margin was 15.1%. "
    "As originally reported, diluted earnings per share for FY2024 were $16.80. "
    "It filed its 10-K in February and has 2.5 billion shares outstanding. "
    "Operating income was six billion dollars. Something else: 42."
)


def test_scan_finds_every_number() -> None:
    found = scan_numbers(TEXT)
    texts = [n.text for n in found]
    assert "$33.12 billion" in texts and "21.8%" in texts and "six billion" in texts
    assert not any(n.digits == "10" for n in found)  # the form name is not a number
    years = [n for n in found if n.context]
    assert {n.digits for n in years} == {"2025", "2024"}


def test_scan_scales_and_signs() -> None:
    by = {n.text: n for n in scan_numbers("Cash was $5m, debt (1.2) million, loss -3 bn.")}
    assert by["$5m"].scale.value == "million"
    assert by["(1.2) million"].value == Decimal("-1.2")
    assert by["-3 bn"].value == Decimal("-3")


def test_rules_bind_metric_period_company(fixture_store: tuple[FactStore, CompanyIndex]) -> None:
    _, companies = fixture_store
    ext = from_text_rules(TEXT, companies=companies)
    got = {(c.metric, c.period, c.written) for c in ext.claims}
    assert ("revenue", "FY2025", "33.12") in got
    assert ("revenue", "FY2024", "27.2") in got
    assert ("revenue_growth", "FY2025", "21.8") in got
    assert ("eps_diluted", "FY2025", "2.01") in got
    assert ("net_margin", "FY2025", "15.1") in got
    assert ("shares_outstanding", "FY2024", "2.5") in got or (
        "shares_outstanding",
        "FY2025",
        "2.5",
    ) in got
    first = next(c for c in ext.claims if c.written == "16.80")
    assert first.basis is not None and first.basis.value == "first_reported"
    assert [u.text for u in ext.unbound] == ["42"]
    # Every number is either in a claim, unbound, or context.
    n_numbers = len(scan_numbers(TEXT))
    assert len(ext.claims) + len(ext.unbound) + len(ext.context) == n_numbers


def test_no_company_means_unbound() -> None:
    ext = from_text_rules("Revenue was $5 billion in fiscal 2024.")
    assert not ext.claims and len(ext.unbound) == 1


def test_figures() -> None:
    claims = from_figures(
        [
            {"metric": "revenue", "period": "FY2025", "value": "33.12", "scale": "billion"},
            {"metric": "net_margin", "period": "FY2025", "value": "15.1"},
        ],
        company="EXMP",
    )
    assert claims[0].unit.value == "USD" and claims[1].unit.value == "percent"
    assert claims[1].kind.value == "ratio"


def test_model_path_lists_what_the_model_missed() -> None:
    def fake(prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        assert "claims" in schema["properties"]
        return {
            "claims": [
                {
                    "company": "EXMP",
                    "metric": "revenue",
                    "period": "FY2025",
                    "value": "33.12",
                    "unit": "USD",
                    "scale": "billion",
                    "kind": "level",
                    "text": "$33.12 billion",
                }
            ]
        }

    ext = from_text("Revenue was $33.12 billion in fiscal 2025 and margin 15.1%.", fake)
    assert len(ext.claims) == 1 and ext.claims[0].span is not None
    assert [u.text for u in ext.unbound] == ["15.1%"]
