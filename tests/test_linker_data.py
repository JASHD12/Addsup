"""T501: the linker data set from inline XBRL, its splits and the leak test (rule 11)."""

from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from datetime import date
from pathlib import Path
from types import ModuleType

import httpx
import pytest

from addsup.facts.fetch import RateLimiter, SecClient
from addsup.linker.data import (
    Item,
    LeakError,
    Splits,
    calendar_for,
    check_separation,
    items_from_ixbrl,
    period_label,
    read_jsonl,
    split,
    unit_name,
    write_jsonl,
)
from addsup.linker.rules import MASK

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/ixbrl/sample.htm").read_text()


def _items() -> list[Item]:
    return items_from_ixbrl(SAMPLE, "0000009001-25-000001")


def test_items_from_the_report() -> None:
    items = _items()
    got = {(i.tag, i.period, i.unit, i.value) for i in items}
    assert got == {
        ("Revenues", "FY2025", "USD", "130.5"),
        ("Revenues", "FY2024", "USD", "60.9"),
        ("Revenues", "Q4 FY2025", "USD", "39.3"),
        ("EarningsPerShareDiluted", "FY2025", "USD/shares", "2.94"),
        ("CashAndCashEquivalentsAtCarryingValue", "FY2025", "USD", "8,589"),
        ("OtherNonoperatingIncomeExpense", "FY2025", "USD", "12"),
    }  # the dimensional fact and the custom tag are left out
    for it in items:
        assert it.text.count(MASK) == 1 and it.text[it.span_start :].startswith(MASK)
        assert it.value not in it.text.replace("$130.5", "").split(MASK)[0][-3:]
        assert it.cik == 9001 and it.fy == 2025 and it.form == "10-K"
    eps = next(i for i in items if i.tag == "EarningsPerShareDiluted")
    assert eps.kind == "row" and eps.text.startswith("Diluted net income per share")
    other = next(i for i in items if i.tag == "OtherNonoperatingIncomeExpense")
    assert other.sign == "-" and other.scale == 6
    hidden = "".join(i.text for i in items)
    assert "EntityCentralIndexKey" not in hidden and "0000009001" not in hidden


def test_units_and_periods() -> None:
    assert unit_name(["USD"]) == "USD"
    assert unit_name(["USD", "/shares"]) == "USD/shares"
    cal = calendar_for(2025, date(2025, 1, 26))
    assert period_label(date(2024, 1, 29), date(2025, 1, 26), cal) == "FY2025"
    assert period_label(date(2024, 4, 29), date(2024, 7, 28), cal) == "Q2 FY2025"
    assert period_label(None, date(2024, 1, 28), cal) == "FY2024"
    assert period_label(date(2024, 1, 29), date(2024, 10, 27), cal) is None  # nine months


def _fake(cik: int, fy: int, n: int = 3) -> list[Item]:
    base = _items()[0]
    return [
        replace(base, id=f"{cik}-{fy}-{k}", cik=cik, fy=fy, text=f"{cik} {fy} {k} {MASK}")
        for k in range(n)
    ]


def test_split_by_company_and_year() -> None:
    items = [it for c in range(1, 200) for fy in (2023, 2024, 2025) for it in _fake(c, fy)]
    s = split(items, study_ciks={5, 6})
    assert s.train and s.test_years and s.test_companies
    assert all(it.cik not in (5, 6) for it in s.train + s.test_years + s.test_companies)
    assert {i.cik for i in s.train}.isdisjoint({i.cik for i in s.test_companies})
    assert max(i.fy for i in s.train) == 2024 and min(i.fy for i in s.test_years) == 2025


def test_the_leak_test_fails_on_a_leak() -> None:
    a, b = _fake(1, 2024), _fake(2, 2025)
    with pytest.raises(LeakError, match="study companies"):
        check_separation(Splits(a, [], []), study_ciks={1})
    with pytest.raises(LeakError, match="shares companies"):
        check_separation(Splits(a, [], _fake(1, 2023)), study_ciks=set())
    with pytest.raises(LeakError, match="fiscal years after"):
        check_separation(Splits(b, [], []), study_ciks=set())
    with pytest.raises(LeakError, match="identical texts"):
        check_separation(Splits(a, [replace(a[0], fy=2025)], []), study_ciks=set())


def test_boilerplate_seen_in_training_is_not_a_test_item() -> None:
    train = _fake(10, 2024)
    later = [replace(train[0], id="x", fy=2025)]
    s = split(train + later, study_ciks=set(), unseen_share=0.0)
    assert s.test_years == []


def test_jsonl_round_trip(tmp_path: Path) -> None:
    items = _items()
    write_jsonl(items, tmp_path / "x.jsonl")
    assert list(read_jsonl(tmp_path / "x.jsonl")) == items


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("linker_data", ROOT / "scripts/linker_data.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_fetch_and_build_offline(tmp_path: Path) -> None:
    sub = {
        "cik": "9001",
        "filings": {
            "recent": {
                "accessionNumber": ["0000009001-25-000001", "0000009001-25-000002"],
                "form": ["10-K", "8-K"],
                "isInlineXBRL": [1, 0],
                "primaryDocument": ["r10k.htm", "pr.htm"],
            }
        },
    }
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        if "submissions" in str(req.url):
            return httpx.Response(200, json=sub)
        return httpx.Response(200, text=SAMPLE)

    client = SecClient(
        "test agent test@example.invalid",
        httpx.MockTransport(handler),
        RateLimiter(sleep=lambda s: None),
    )
    script = _script()
    assert script.fetch(client, [9001], tmp_path / "docs", 6) == 1
    assert seen[-1].endswith("/9001/000000900125000001/r10k.htm")
    counts = script.build(tmp_path / "docs", {4242}, tmp_path / "out", tmp_path / "rec")
    assert counts["items"] == 6
    assert sum(counts[k] for k in ("train", "test_years", "test_companies")) == 6
    assert (tmp_path / "rec" / "CHAIN.jsonl").exists()
    assert json.loads((tmp_path / "rec" / "CHAIN.jsonl").read_text().splitlines()[0])["path"]
