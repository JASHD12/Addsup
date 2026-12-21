"""HTTP API (T402), for the Space: the checker, the facts and the MCP endpoint.

    uv run uvicorn addsup.api:app --port 7860

Nothing a user sends is stored or logged (rule 9): there is no request-body logging, no
database and no cache of inputs; the access log is off. The static site in ``web/`` is
served at ``/`` when it is present.
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from addsup import __version__
from addsup.facts.model import parse_as_of
from addsup.mcp_server import build_server, service
from addsup.service import FactHistory
from addsup.verify.report import Report

MAX_TEXT = 50_000
MAX_CLAIMS = 500


class ClaimsIn(BaseModel):
    claims: list[dict[str, Any]] = Field(max_length=MAX_CLAIMS)
    as_of: str | None = None


class TextIn(BaseModel):
    text: str = Field(max_length=MAX_TEXT)
    company: str
    period: str | None = None
    as_of: str | None = None


def _as_of(text: str | None) -> Any:
    try:
        return parse_as_of(text) if text else None
    except ValueError as e:
        raise HTTPException(422, f"bad as_of: {e}") from e


def create_app(web_dir: Path | None = None) -> FastAPI:
    mcp = build_server()
    mcp_app = mcp.streamable_http_app(
        streamable_http_path="/", stateless_http=True, json_response=True, host="0.0.0.0"
    )

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        title="AddsUp",
        version=__version__,
        description="Checks numbers about US listed companies against their SEC filings.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"]
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"version": __version__, "snapshot": service().snapshot}

    @app.get("/api/companies")
    def companies(q: str = Query(min_length=1, max_length=100)) -> list[dict[str, Any]]:
        return [
            {"cik": c.cik, "ticker": c.ticker, "name": c.name} for c in service().resolve_company(q)
        ]

    @app.get("/api/history")
    def history(company: str, metric: str, period: str, as_of: str | None = None) -> FactHistory:
        try:
            return service().history(company, metric, period, _as_of(as_of))
        except (LookupError, ValueError) as e:
            raise HTTPException(404, str(e)) from e

    @app.get("/api/facts")
    def facts(company: str, period: str, as_of: str | None = None) -> list[FactHistory]:
        try:
            return service().facts(company, period, _as_of(as_of))
        except (LookupError, ValueError) as e:
            raise HTTPException(404, str(e)) from e

    @app.post("/api/verify/claims")
    def verify_claims(body: ClaimsIn) -> Report:
        try:
            return service().verify_claims(body.claims, _as_of(body.as_of))
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.post("/api/verify/text")
    def verify_text(body: TextIn) -> Report:
        return service().verify_text(body.text, body.company, body.period, _as_of(body.as_of))

    app.mount("/mcp", mcp_app)
    web = web_dir if web_dir is not None else Path(os.environ.get("ADDSUP_WEB", "web"))
    if web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


app = create_app()
