"""T004: the snapshot script refuses without a User-Agent, keeps the rate, writes a manifest."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from addsup.facts.fetch import (
    MissingUserAgent,
    RateLimiter,
    SecClient,
    take_snapshot,
    user_agent_from_env,
)
from addsup.facts.snapshot import ManifestError, Snapshot, verify_manifest
from tests.fixtures.synthetic import example_corp


def test_refuses_without_user_agent() -> None:
    with pytest.raises(MissingUserAgent):
        user_agent_from_env({})
    with pytest.raises(MissingUserAgent):
        user_agent_from_env({"SEC_USER_AGENT": "no contact"})
    assert user_agent_from_env({"SEC_USER_AGENT": "A b@c.org"}) == "A b@c.org"


def test_script_exits_without_user_agent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import importlib.util

    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    spec = importlib.util.spec_from_file_location(
        "snapshot_script", Path(__file__).parents[1] / "scripts" / "snapshot.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path), "--shortlist", "3"]) == 2


def test_rate_limiter_never_exceeds_five_per_second() -> None:
    t = [0.0]
    slept: list[float] = []

    def sleep(d: float) -> None:
        slept.append(d)
        t[0] += d

    lim = RateLimiter(rate=5.0, clock=lambda: t[0], sleep=sleep)
    for _ in range(11):
        lim.wait()
    assert t[0] == pytest.approx(2.0)  # 11 requests take at least 2 seconds


def _transport(seen: list[httpx.Request]) -> httpx.MockTransport:
    b = example_corp()

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        url = str(request.url)
        if url.endswith("company_tickers.json"):
            return httpx.Response(
                200, json={"0": {"cik_str": 1001, "ticker": "EXMP", "title": "EXAMPLE CORP"}}
            )
        if "companyfacts/CIK0000001001" in url:
            return httpx.Response(200, json=b.companyfacts())
        if "submissions/CIK0000001001" in url:
            return httpx.Response(200, json=b.submissions())
        if url.endswith("-index-headers.html"):
            return httpx.Response(200, text="<ACCEPTANCE-DATETIME>20240301161000\n")
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_take_snapshot_and_load(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []
    client = SecClient(
        "AddsUp test t@example.org", transport=_transport(seen), limiter=RateLimiter(rate=1e9)
    )
    manifest = take_snapshot(
        client,
        tmp_path,
        [1001, 9999],
        headers_for=("10-K",),
        now=lambda: datetime(2026, 12, 22, tzinfo=UTC),
        log=lambda _: None,
    )
    assert all(r.headers["User-Agent"] == "AddsUp test t@example.org" for r in seen)
    assert "companyfacts/CIK0000001001.json" in manifest["files"]
    assert "companyfacts/CIK0000009999.json" not in manifest["files"]
    snap = Snapshot(tmp_path)
    store = snap.store()
    rows = store.facts(1001, ["Revenues"])
    assert rows
    # Header times replace imputed ones for 10-K filings.
    k = [r for r in rows if r.form == "10-K"]
    assert all(r.accepted_source == "sgml_header" for r in k)
    assert snap.companies().resolve("EXMP") is not None


def test_manifest_detects_change(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []
    client = SecClient("A t@example.org", transport=_transport(seen), limiter=RateLimiter(1e9))
    take_snapshot(client, tmp_path, [1001], log=lambda _: None)
    path = tmp_path / "companyfacts" / "CIK0000001001.json"
    data = json.loads(path.read_text())
    data["entityName"] = "CHANGED"
    path.write_text(json.dumps(data))
    with pytest.raises(ManifestError):
        verify_manifest(tmp_path)


def test_retry_on_429(tmp_path: Path) -> None:
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return httpx.Response(429) if calls[0] < 3 else httpx.Response(200, json={"ok": 1})

    client = SecClient(
        "A t@example.org",
        transport=httpx.MockTransport(handler),
        limiter=RateLimiter(1e9),
        sleep=lambda _: None,
    )
    assert client.json("https://data.sec.gov/x") == {"ok": 1}
    assert calls[0] == 3
