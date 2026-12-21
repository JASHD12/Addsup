"""The answer every arm returns: prose plus a figures list.

A number in the prose that matches no listed figure counts as unlisted. The model writes
the answer as one JSON object, inside a ```json block or alone.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from addsup.verify.extract import NumberMention, scan_numbers


class Figure(BaseModel):
    metric: str
    period: str
    value: str
    unit: str | None = None
    scale: str = "one"
    basis: str | None = None
    company: str | None = None


class Answer(BaseModel):
    prose: str
    figures: list[Figure] = Field(default_factory=list)


ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "prose": {"type": "string"},
        "figures": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "metric": {"type": "string"},
                    "period": {"type": "string"},
                    "value": {"type": "string"},
                    "unit": {"type": "string"},
                    "scale": {
                        "type": "string",
                        "enum": ["one", "thousand", "million", "billion"],
                    },
                    "basis": {"type": ["string", "null"]},
                },
                "required": ["metric", "period", "value", "scale"],
            },
        },
    },
    "required": ["prose", "figures"],
}

FORMAT_RULES = """Answer format: one JSON object and nothing else, as
{"prose": "<your text>", "figures": [{"metric": "...", "period": "FY2024", "value": "61.2",
"unit": "USD", "scale": "billion", "basis": null}]}
List every number of the prose in "figures", written exactly as in the prose. Metrics:
revenue, operating_income, net_income, eps_diluted, total_assets, total_liabilities,
shareholders_equity, operating_cash_flow, cash, shares_outstanding, revenue_growth,
net_margin, operating_margin. Units: USD, USD/shares, shares, percent. Basis:
"first_reported", "restated" or null."""

_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


class AnswerError(ValueError):
    pass


def _json_objects(text: str) -> list[str]:
    blocks = _BLOCK.findall(text)
    if blocks:
        return list(reversed(blocks))
    start = text.find("{")
    end = text.rfind("}")
    return [text[start : end + 1]] if 0 <= start < end else []


def parse_answer(text: str) -> Answer:
    for raw in _json_objects(text):
        try:
            data = json.loads(raw)
            return Answer.model_validate(data)
        except (json.JSONDecodeError, ValidationError):
            continue
    raise AnswerError("no answer object in the model output")


def _same(a: Decimal, digits: str) -> bool:
    try:
        return a == Decimal(digits.replace(",", ""))
    except InvalidOperation:
        return False


def unlisted(answer: Answer) -> list[NumberMention]:
    """Numbers of the prose (not years, quarter labels or form names) with no figure."""
    out = []
    values = [f.value.replace(",", "").lstrip("+") for f in answer.figures]
    for n in scan_numbers(answer.prose):
        if n.context:
            continue
        if not any(_same(n.value, v) or _same(-n.value, v) for v in values):
            out.append(n)
    return out
