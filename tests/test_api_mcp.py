"""T402 and T404: the HTTP API and the MCP server, offline on the demo snapshot."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp import Client

from addsup.mcp_server import build_server, service

READ_ONLY_TOOLS = {
    "resolve_company",
    "get_fact",
    "get_fact_history",
    "verify_claims",
    "verify_text",
}


@pytest.fixture(autouse=True)
def demo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADDSUP_SNAPSHOT", "demo")
    service.cache_clear()


def test_mcp_tools_are_five_read_only_with_schemas() -> None:
    async def go() -> list[Any]:
        async with Client(build_server(), raise_exceptions=True) as c:
            return list((await c.list_tools()).tools)

    tools = anyio.run(go)
    assert {t.name for t in tools} == READ_ONLY_TOOLS
    for t in tools:
        assert t.title and t.description and t.output_schema
        assert t.annotations is not None and t.annotations.read_only_hint is True
        assert t.annotations.destructive_hint is False


def test_mcp_history_and_verify() -> None:
    async def go() -> tuple[Any, Any, Any]:
        async with Client(build_server(), raise_exceptions=True) as c:
            h = await c.call_tool(
                "get_fact_history", {"company": "EXMP", "metric": "eps_diluted", "period": "FY2024"}
            )
            v = await c.call_tool(
                "verify_claims",
                {
                    "claims": [
                        {
                            "company": "EXMP",
                            "metric": "eps_diluted",
                            "period": "FY2024",
                            "value": "16.8",
                            "unit": "USD/shares",
                        }
                    ]
                },
            )
            bad = await c.call_tool(
                "get_fact", {"company": "NOPE", "metric": "revenue", "period": "FY2024"}
            )
            return h, v, bad

    h, v, bad = anyio.run(go)
    values = [x["value"] for x in h.structured_content["versions"]]
    assert values == ["16.8", "1.68"]
    verdict = v.structured_content["verdicts"][0]
    assert verdict["status"] == "verified" and verdict["basis"] == "first_reported"
    assert bad.is_error


def _client() -> TestClient:
    from addsup.api import create_app

    return TestClient(create_app(web_dir=Path("web")))


def test_api_routes() -> None:
    with _client() as c:
        assert c.get("/api/health").json()["snapshot"].startswith("demo")
        assert c.get("/api/companies", params={"q": "EXMP"}).json()[0]["cik"] == 1001
        h = c.get(
            "/api/history", params={"company": "EXMP", "metric": "revenue", "period": "FY2024"}
        )
        assert h.status_code == 200 and h.json()["versions"]
        assert (
            c.get(
                "/api/history", params={"company": "NOPE", "metric": "revenue", "period": "FY2024"}
            ).status_code
            == 404
        )
        r = c.post(
            "/api/verify/text",
            json={"text": "EXMP's diluted EPS for fiscal 2024 was $16.80.", "company": "EXMP"},
        )
        assert r.status_code == 200 and r.json()["summary"]["verified"] == 1
        assert (
            c.post("/api/verify/text", json={"text": "x" * 50_001, "company": "EXMP"}).status_code
            == 422
        )


def test_api_serves_mcp_statelessly() -> None:
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    init = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
    }
    with _client() as c:
        r = c.post("/mcp/", json=init, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["result"]["serverInfo"]["name"] == "addsup"


def test_nothing_pasted_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    secret = "PASTEDTEXT-7f3a sales were $999 billion"
    caplog.set_level(logging.DEBUG)
    with _client() as c:
        c.post("/api/verify/text", json={"text": secret, "company": "EXMP"})
    assert "PASTEDTEXT-7f3a" not in caplog.text


def test_server_json_matches_the_package() -> None:
    data = json.loads(Path("server.json").read_text())
    assert data["name"].endswith("/addsup")
    pkg = data["packages"][0]
    assert pkg["registryType"] == "pypi" and pkg["identifier"] == "addsup"
    assert pkg["transport"]["type"] == "stdio"
