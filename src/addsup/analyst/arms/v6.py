"""V6: numbers by reference (T209).

The model never types a figure. It writes placeholders ``{f1}`` in the prose and, for each,
the metric and period it is meant to be and its source: one fact row id, or a growth or
ratio over two row ids. The renderer fills in the values from the rows. Decoding is
constrained by a grammar whose row ids are exactly the rows the agent fetched; digits
outside placeholders are allowed only in years, quarter labels and form names.

What is left to get wrong is the reference: a row of the wrong period, metric or version.
The checker tests each rendered figure against the metric and period it was meant to be,
so a reference to the wrong row is ``contradicted``.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from addsup.analyst.answer import Answer, Figure
from addsup.analyst.arms.base import ArmResult, Run, prompt
from addsup.analyst.render import format_value, phrase
from addsup.facts.concepts import DERIVED, METRICS
from addsup.facts.model import FactRow

FORMS = ("10-K/A", "10-Q/A", "10-K", "10-Q", "8-K")
REF = re.compile(r"\{f[1-9][0-9]?\}")
ALLOWED = re.compile(
    r"\{f[1-9][0-9]?\}"
    r"|(?:10-K/A|10-Q/A|10-K|10-Q|8-K)"
    r"|Q[1-4]"
    r"|(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])"
)


class Source(BaseModel):
    row: str | None = None
    op: Literal["growth", "ratio"] | None = None
    rows: list[str] | None = None


class RefFigure(BaseModel):
    key: str
    metric: str
    period: str
    scale: str = "one"
    basis: str | None = None
    source: Source


class RefAnswer(BaseModel):
    prose: str
    figures: list[RefFigure]


def digits_ok(prose: str) -> bool:
    """No digit outside a placeholder, a year, a quarter label or a form name."""
    return not any(ch.isdigit() for ch in ALLOWED.sub("", prose))


class RenderError(ValueError):
    pass


def _value(fig: RefFigure, rows: dict[str, FactRow]) -> Decimal:
    s = fig.source
    if s.row is not None:
        if s.row not in rows:
            raise RenderError(f"unknown row {s.row}")
        return rows[s.row].val
    if s.op is None or not s.rows or len(s.rows) != 2:
        raise RenderError(f"bad source for {fig.key}")
    for r in s.rows:
        if r not in rows:
            raise RenderError(f"unknown row {r}")
    a, b = rows[s.rows[0]].val, rows[s.rows[1]].val
    if b == 0:
        raise RenderError("division by zero")
    return (a / b - 1) * 100 if s.op == "growth" else a / b * 100


def render(ref: RefAnswer, rows: dict[str, FactRow]) -> Answer:
    if not digits_ok(ref.prose):
        raise RenderError("digits outside references")
    keys = {f.key for f in ref.figures}
    for m in REF.finditer(ref.prose):
        if m.group(0)[1:-1] not in keys:
            raise RenderError(f"placeholder {m.group(0)} has no figure")
    prose = ref.prose
    figures = []
    for f in ref.figures:
        if f.metric not in METRICS and f.metric not in DERIVED:
            raise RenderError(f"unknown metric {f.metric}")
        digits, scale = format_value(_value(f, rows), f.metric, f.scale)
        prose = prose.replace("{" + f.key + "}", phrase(digits, scale, f.metric))
        figures.append(
            Figure(metric=f.metric, period=f.period, value=digits, scale=scale, basis=f.basis)
        )
    return Answer(prose=prose, figures=figures)


def _alt(items: list[str]) -> str:
    return " | ".join(json.dumps(json.dumps(x)) for x in items)


def grammar(row_ids: list[str]) -> str:
    """A GBNF grammar (as accepted by vLLM's structured outputs) for the V6 answer."""
    ids = _alt(sorted(set(row_ids))) or '"\\"none\\""'
    metrics = _alt([*METRICS, *DERIVED])
    forms = " | ".join(json.dumps(f) for f in FORMS)
    return "\n".join(
        [
            'root ::= "{" ws "\\"prose\\"" ws ":" ws "\\"" prose "\\"" ws "," ws '
            '"\\"figures\\"" ws ":" ws "[" ws (figure (ws "," ws figure)*)? ws "]" ws "}"',
            "prose ::= (char | ref | year | quarter | form)*",
            'char ::= [^"\\\\0-9\\x00-\\x1f] | "\\\\\\""',
            'ref ::= "{f" [1-9] [0-9]? "}"',
            'year ::= ("19" | "20") [0-9] [0-9]',
            'quarter ::= "Q" [1-4]',
            f"form ::= {forms}",
            'figure ::= "{" ws "\\"key\\"" ws ":" ws "\\"f" [1-9] [0-9]? "\\"" ws "," ws '
            '"\\"metric\\"" ws ":" ws metric ws "," ws "\\"period\\"" ws ":" ws period ws "," ws '
            '"\\"scale\\"" ws ":" ws scale ws "," ws "\\"basis\\"" ws ":" ws basis ws "," ws '
            '"\\"source\\"" ws ":" ws source ws "}"',
            f"metric ::= {metrics}",
            'period ::= "\\"" ("Q" [1-4] " ")? "FY" ("19" | "20") [0-9] [0-9] "\\""',
            'scale ::= "\\"one\\"" | "\\"thousand\\"" | "\\"million\\"" | "\\"billion\\""',
            'basis ::= "null" | "\\"first_reported\\"" | "\\"restated\\""',
            'source ::= "{" ws "\\"row\\"" ws ":" ws rowid ws "}" | "{" ws "\\"op\\"" ws ":" ws '
            '("\\"growth\\"" | "\\"ratio\\"") ws "," ws "\\"rows\\"" ws ":" ws "[" ws rowid ws '
            '"," ws rowid ws "]" ws "}"',
            f"rowid ::= {ids}",
            "ws ::= [ \\t\\n]*",
        ]
    )


def parse_ref_answer(text: str) -> RefAnswer:
    start, end = text.find("{"), text.rfind("}")
    if not 0 <= start < end:
        raise RenderError("no answer object")
    try:
        return RefAnswer.model_validate(json.loads(text[start : end + 1]))
    except (json.JSONDecodeError, ValidationError) as e:
        raise RenderError(str(e)) from e


def v6(run: Run) -> ArmResult:
    gather = run.agent(
        prompt("referencer"), run.user(run.question.text()), name="referencer-gather"
    )
    if not gather.finished:
        return run.result("step_limit", None, gather.final)
    ids = sorted(run.tools.seen_rows)
    g = grammar(ids)
    from addsup.analyst.gateway import Message

    messages = [*gather.messages, Message(role="user", content=prompt("v6_write"))]
    with run.tracer.span(
        "chat write", gen_ai__operation__name="chat", addsup__grammar_rows=len(ids)
    ):
        out = run.model.complete(messages, [], run.params(grammar=g))
    raw = out.message.content
    extra: dict[str, Any] = {"rows_offered": len(ids)}
    try:
        ref = parse_ref_answer(raw)
        answer = render(ref, run.tools.seen_rows)
    except RenderError as e:
        return run.result("invalid_structure", None, raw, error=str(e), **extra)
    extra["references"] = [f.model_dump() for f in ref.figures]
    return run.result("ok", answer, raw, **extra)
