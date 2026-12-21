"""The four tools of every arm (T202): read-only, and as of the question's time.

- ``get_facts``: raw rows with all versions; the agent has to pick the right one. Each row
  has an id that arm V6 uses as a reference.
- ``list_filings``: the company's filings visible at the as-of time.
- ``get_section``: a section of a filing's text, when the snapshot holds it.
- ``calc``: arithmetic on numbers (no names, no calls), exact in decimal.
"""

from __future__ import annotations

import ast
import hashlib
import json
import operator
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, DivisionByZero, InvalidOperation, getcontext
from pathlib import Path
from typing import Any

from addsup.analyst.gateway import ToolCall, ToolSpec
from addsup.facts.concepts import METRICS
from addsup.facts.model import FactRow
from addsup.facts.periods import parse_period
from addsup.service import Service
from addsup.verify.resolve import Resolver

MAX_ROWS = 60


def row_id(row: FactRow) -> str:
    key = f"{row.cik}|{row.tag}|{row.unit}|{row.start}|{row.end}|{row.accn}"
    return "r" + hashlib.sha1(key.encode()).hexdigest()[:8]


def row_dict(row: FactRow, label: str | None) -> dict[str, Any]:
    return {
        "id": row_id(row),
        "tag": row.tag,
        "unit": row.unit,
        "start": row.start.isoformat() if row.start else None,
        "end": row.end.isoformat(),
        "period": label,
        "value": str(row.val),
        "form": row.form,
        "accn": row.accn,
        "filed": row.filed.isoformat(),
        "accepted": row.accepted.isoformat() if row.accepted else None,
        "fy": row.fy,
        "fp": row.fp,
    }


SPECS: list[ToolSpec] = [
    ToolSpec(
        name="get_facts",
        title="Get facts",
        description=(
            "Rows the company filed for one metric, every version, oldest first. Optional "
            "period (FY2024 or Q3 FY2024) keeps rows of that period. Rows of later filings "
            "may restate earlier ones; pick the version you mean."
        ),
        parameters={
            "type": "object",
            "properties": {
                "company": {"type": "string", "description": "Ticker or CIK"},
                "metric": {"type": "string", "enum": list(METRICS)},
                "period": {"type": "string"},
            },
            "required": ["company", "metric"],
        },
    ),
    ToolSpec(
        name="list_filings",
        title="List filings",
        description="The company's 10-K and 10-Q filings visible now: form, accession, dates.",
        parameters={
            "type": "object",
            "properties": {"company": {"type": "string"}},
            "required": ["company"],
        },
    ),
    ToolSpec(
        name="get_section",
        title="Get section",
        description="Text of one section of a filing (for example 'mda' or 'notes').",
        parameters={
            "type": "object",
            "properties": {
                "company": {"type": "string"},
                "accn": {"type": "string"},
                "section": {"type": "string"},
            },
            "required": ["company", "accn", "section"],
        },
    ),
    ToolSpec(
        name="calc",
        title="Calculate",
        description="Evaluate arithmetic: + - * / ** and parentheses on decimal numbers.",
        parameters={
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
        },
    ),
]

_OPS: dict[type, Callable[..., Decimal]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def calc(expression: str) -> Decimal:
    """Exact decimal arithmetic on a parsed expression; anything else is refused."""
    getcontext().prec = 34
    if len(expression) > 500:
        raise ValueError("expression too long")
    tree = ast.parse(expression.replace(",", ""), mode="eval")

    def ev(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return Decimal(str(node.value))
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            if isinstance(node.op, ast.Pow):
                exp = ev(node.right)
                if abs(exp) > 10:
                    raise ValueError("exponent too large")
                return _OPS[ast.Pow](ev(node.left), exp)
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ValueError(f"not allowed in calc: {ast.dump(node)[:60]}")

    try:
        return ev(tree)
    except (DivisionByZero, InvalidOperation, ZeroDivisionError) as e:
        raise ValueError("division by zero") from e


@dataclass
class Tools:
    """The tools bound to one snapshot and one as-of time."""

    service: Service
    as_of: datetime | None
    sections: Path | None = None
    seen_rows: dict[str, FactRow] = field(default_factory=dict)

    specs = SPECS

    def _company(self, text: str) -> tuple[int, str]:
        c = self.service.companies.resolve(text)
        if c is None:
            raise LookupError(f"unknown company: {text}")
        return c.cik, c.ticker

    def get_facts(self, company: str, metric: str, period: str | None = None) -> dict[str, Any]:
        cik, ticker = self._company(company)
        if metric not in METRICS:
            raise LookupError(f"unknown metric: {metric}")
        m = METRICS[metric]
        res = Resolver(self.service.store, cik, self.as_of)
        want = parse_period(period).label if period else None
        rows = []
        for r in res.rows:
            if r.tag not in m.tags or r.unit != m.unit.value:
                continue
            label = res.label_period(r)
            if want is not None and label != want:
                continue
            self.seen_rows[row_id(r)] = r
            rows.append(row_dict(r, label))
        truncated = len(rows) > MAX_ROWS
        return {
            "company": ticker,
            "metric": metric,
            "rows": rows[-MAX_ROWS:],
            "truncated": truncated,
        }

    def list_filings(self, company: str) -> dict[str, Any]:
        cik, ticker = self._company(company)
        seen: dict[str, dict[str, Any]] = {}
        for r in self.service.store.facts(cik, None, self.as_of):
            if r.accn not in seen:
                seen[r.accn] = {
                    "accn": r.accn,
                    "form": r.form,
                    "filed": r.filed.isoformat(),
                    "accepted": r.accepted.isoformat() if r.accepted else None,
                    "url": r.filing_url,
                }
        return {"company": ticker, "filings": list(seen.values())}

    def get_section(self, company: str, accn: str, section: str) -> dict[str, Any]:
        cik, ticker = self._company(company)
        visible = {f["accn"] for f in self.list_filings(company)["filings"]}
        if accn not in visible:
            return {"error": "no such filing visible at the as-of time"}
        safe = "".join(ch for ch in section.lower() if ch.isalnum() or ch == "_")
        if self.sections is None:
            return {"error": "the snapshot holds no filing text"}
        path = self.sections / str(cik) / accn / f"{safe}.txt"
        if not path.is_file():
            return {"error": f"no section {safe!r} for {accn}"}
        return {"company": ticker, "accn": accn, "section": safe, "text": path.read_text()}

    def calc(self, expression: str) -> dict[str, Any]:
        return {"expression": expression, "result": str(calc(expression))}

    def call(self, call: ToolCall) -> str:
        """Run one tool call; errors come back as text for the model, never raise."""
        fns: dict[str, Callable[..., dict[str, Any]]] = {
            "get_facts": self.get_facts,
            "list_filings": self.list_filings,
            "get_section": self.get_section,
            "calc": self.calc,
        }
        fn = fns.get(call.name)
        if fn is None:
            return json.dumps({"error": f"no tool {call.name}"})
        try:
            out = fn(**call.arguments)
        except (LookupError, ValueError, TypeError, SyntaxError) as e:
            out = {"error": str(e)}
        return json.dumps(out)
