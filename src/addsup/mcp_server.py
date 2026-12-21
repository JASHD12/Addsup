"""The MCP server (T404): five read-only tools with output schemas, titles and read-only
hints. Stateless Streamable HTTP (mounted in the API at ``/mcp``) and stdio. No sampling,
tasks, elicitation or OAuth.

    uv run python -m addsup.mcp_server            # stdio
    uv run python -m addsup.mcp_server --http     # http://127.0.0.1:8000/mcp

The snapshot comes from ``$ADDSUP_SNAPSHOT`` (default ``data/snapshot/latest``; ``demo``
for the invented demo companies). Nothing a client sends is stored or logged (rule 9).
"""

from __future__ import annotations

import argparse
import os
from functools import lru_cache
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from addsup import __version__
from addsup.facts.model import parse_as_of
from addsup.service import FactHistory, Service
from addsup.verify.report import Report

INSTRUCTIONS = (
    "AddsUp checks numbers about US listed companies against what the companies filed with "
    "the SEC (XBRL company facts). It reports verified, contradicted or not checkable, with "
    "the filed fact and its filing. It never gives investment advice."
)


@lru_cache(maxsize=1)
def service() -> Service:
    return Service.load(os.environ.get("ADDSUP_SNAPSHOT"))


def _as_of(text: str | None) -> Any:
    return parse_as_of(text) if text else None


class CompanyMatch(BaseModel):
    cik: int
    ticker: str
    name: str


class CompanyMatches(BaseModel):
    matches: list[CompanyMatch]


class FactValue(BaseModel):
    company: str
    metric: str
    period: str
    found: bool
    value: str | None = Field(default=None, description="The latest version at the as-of time")
    basis: str | None = None
    accn: str | None = None
    form: str | None = None
    url: str | None = None
    versions: int = 0
    message: str | None = None


def _read(title: str) -> ToolAnnotations:
    return ToolAnnotations(
        title=title,
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )


def build_server() -> MCPServer:
    server = MCPServer(
        name="addsup",
        title="AddsUp",
        instructions=INSTRUCTIONS,
        version=__version__,
        website_url="https://github.com/JASHD12/Addsup",
    )

    @server.tool(
        title="Resolve company",
        description="Find a company by ticker, CIK or part of its name.",
        annotations=_read("Resolve company"),
        structured_output=True,
    )
    def resolve_company(query: str) -> CompanyMatches:
        found = service().resolve_company(query)
        return CompanyMatches(
            matches=[CompanyMatch(cik=c.cik, ticker=c.ticker, name=c.name) for c in found]
        )

    @server.tool(
        title="Get fact",
        description=(
            "The filed value of one metric for one fiscal period (FY2024 or Q3 FY2024), as "
            "visible at an optional as-of time. Metrics: revenue, operating_income, net_income, "
            "eps_diluted, total_assets, total_liabilities, shareholders_equity, "
            "operating_cash_flow, cash, shares_outstanding."
        ),
        annotations=_read("Get fact"),
        structured_output=True,
    )
    def get_fact(company: str, metric: str, period: str, as_of: str | None = None) -> FactValue:
        h = service().history(company, metric, period, _as_of(as_of))
        if not h.versions:
            return FactValue(
                company=h.company, metric=metric, period=h.period, found=False, message=h.message
            )
        last = next((v for v in reversed(h.versions) if not v.suspect), h.versions[-1])
        return FactValue(
            company=h.company,
            metric=metric,
            period=h.period,
            found=True,
            value=last.value,
            basis=last.basis,
            accn=last.fact.accn,
            form=last.fact.form,
            url=last.fact.url,
            versions=len(h.versions),
        )

    @server.tool(
        title="Get fact history",
        description=(
            "Every filed version of one metric for one period: first reported, revisions, "
            "restatements and split adjustments, each with its filing."
        ),
        annotations=_read("Get fact history"),
        structured_output=True,
    )
    def get_fact_history(
        company: str, metric: str, period: str, as_of: str | None = None
    ) -> FactHistory:
        return service().history(company, metric, period, _as_of(as_of))

    @server.tool(
        title="Verify claims",
        description=(
            "Check structured claims: each with company, metric, period, value as written, "
            "unit (USD, USD/shares, shares, percent), scale (one, thousand, million, billion), "
            "kind (level, change_pct, ratio) and optional basis (first_reported, restated)."
        ),
        annotations=_read("Verify claims"),
        structured_output=True,
    )
    def verify_claims(claims: list[dict[str, Any]], as_of: str | None = None) -> Report:
        return service().verify_claims(claims, _as_of(as_of))

    @server.tool(
        title="Verify text",
        description=(
            "Find the numbers in a text about one company and check each against the filings. "
            "Numbers that cannot be bound to a metric and period are listed as unbound."
        ),
        annotations=_read("Verify text"),
        structured_output=True,
    )
    def verify_text(
        text: str, company: str, period: str | None = None, as_of: str | None = None
    ) -> Report:
        return service().verify_text(text, company, period, _as_of(as_of))

    return server


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="AddsUp MCP server")
    p.add_argument("--http", action="store_true", help="stateless Streamable HTTP")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args(argv)
    server = build_server()
    if args.http:
        server.run(
            "streamable-http",
            host=args.host,
            port=args.port,
            stateless_http=True,
            json_response=True,
        )
    else:
        server.run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
