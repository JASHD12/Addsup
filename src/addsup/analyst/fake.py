"""A deterministic fake model that plays every role of every arm, offline (rule 7).

It is a test double, not a model: its error rates are parameters, so nothing measured on
it says anything about a real model. It exists so that every arm, the cap, the cache, the
traces and the study runner can run end to end without a GPU.

The arms' prompts start with ``ROLE: <role>`` and carry the question in a fenced ``task``
block; drafts come in ``draft`` blocks and the checker's report in a ``report`` block.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from addsup.analyst.gateway import (
    Completion,
    Message,
    Params,
    ToolCall,
    ToolSpec,
    Usage,
    approx_tokens,
    messages_text,
)
from addsup.analyst.render import format_value, sentence
from addsup.facts.concepts import DERIVED, METRICS
from addsup.facts.periods import parse_period

FENCE = re.compile(r"```(task|draft|report)\s*\n(.*?)\n```", re.DOTALL)
SLIPS = ("digits", "scale", "other_period", "old_version")
AREAS = {
    "income": {"revenue", "operating_income", "net_income", "eps_diluted"},
    "balance": {
        "total_assets",
        "total_liabilities",
        "shareholders_equity",
        "cash",
        "shares_outstanding",
        "operating_cash_flow",
    },
    "derived": set(DERIVED),
}


def blocks(messages: Sequence[Message], kind: str) -> list[Any]:
    out = []
    for m in messages:
        if m.role in ("user", "system"):
            for k, body in FENCE.findall(m.content):
                if k == kind:
                    try:
                        out.append(json.loads(body))
                    except json.JSONDecodeError:
                        continue
    return out


def role_of(messages: Sequence[Message]) -> tuple[str, str]:
    for m in messages:
        if m.role == "system" and m.content.startswith("ROLE:"):
            head = m.content.split("\n", 1)[0][5:].strip().split()
            return head[0], (head[1] if len(head) > 1 else "")
    return "analyst", ""


def rows_seen(messages: Sequence[Message]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    fetched: set[str] = set()
    for m in messages:
        if m.role != "tool" or m.name != "get_facts":
            continue
        try:
            data = json.loads(m.content)
        except json.JSONDecodeError:
            continue
        metric = data.get("metric")
        if not metric:
            continue
        fetched.add(metric)
        for r in data.get("rows", []):
            if r.get("period"):
                out.setdefault((metric, r["period"]), []).append(r)
    out[("__fetched__", "")] = [{"metric": x} for x in sorted(fetched)]
    return out


def operands(metric: str, period: str) -> list[tuple[str, str]]:
    if metric in METRICS:
        return [(metric, period)]
    d = DERIVED[metric]
    if d.denominator is None:
        return [(d.numerator, period), (d.numerator, parse_period(period).prior().label)]
    return [(d.numerator, period), (d.denominator, period)]


@dataclass
class FakeModel:
    error_rate: float = 0.15
    seed: int = 0
    label: str = "fake"

    @property
    def name(self) -> str:
        return f"{self.label}(error_rate={self.error_rate},seed={self.seed})"

    # deterministic draws

    def _u(self, *parts: object) -> float:
        h = hashlib.sha256("|".join(map(str, (self.seed, *parts))).encode()).digest()
        return int.from_bytes(h[:8], "big") / 2**64

    def _slip(
        self, params: Params, task: dict[str, Any], role: str, req: dict[str, Any]
    ) -> str | None:
        rate = self.error_rate / 2 if params.thinking else self.error_rate
        run = params.seed if params.temperature > 0 else 0
        key = (task.get("question_id"), role, req["metric"], req["period"], run)
        if self._u("slip", *key) >= rate:
            return None
        return SLIPS[int(self._u("kind", *key) * len(SLIPS))]

    # values from the rows the agent fetched

    def _base(
        self,
        rows: dict[tuple[str, str], list[dict[str, Any]]],
        metric: str,
        period: str,
        basis: str | None,
    ) -> tuple[Decimal, str] | None:
        found = rows.get((metric, period))
        if not found:
            return None
        r = found[0] if basis == "first_reported" else found[-1]
        return Decimal(r["value"]), r["id"]

    def value(
        self,
        rows: dict[tuple[str, str], list[dict[str, Any]]],
        req: dict[str, Any],
        slip: str | None = None,
    ) -> tuple[Decimal, list[str]] | None:
        metric, period, basis = req["metric"], req["period"], req.get("basis")
        if slip == "other_period":
            period = parse_period(period).prior().label
        if slip == "old_version":
            basis = "first_reported" if basis != "first_reported" else "restated"
        vals = [self._base(rows, m, p, basis) for m, p in operands(metric, period)]
        if any(v is None for v in vals):
            return None
        nums = [v[0] for v in vals if v is not None]
        ids = [v[1] for v in vals if v is not None]
        if metric in METRICS:
            x = nums[0]
        elif nums[1] == 0:
            return None
        elif DERIVED[metric].denominator is None:
            x = (nums[0] / nums[1] - 1) * 100
        else:
            x = nums[0] / nums[1] * 100
        if slip == "digits":
            x = x * Decimal("1.09")
        return x, ids

    def figure(
        self,
        rows: dict[tuple[str, str], list[dict[str, Any]]],
        req: dict[str, Any],
        slip: str | None,
    ) -> dict[str, Any] | None:
        got = self.value(rows, req, slip) or self.value(rows, req, None)
        if got is None:
            return None
        digits, scale = format_value(got[0], req["metric"])
        if slip == "scale" and scale in ("million", "billion"):
            scale = "million" if scale == "billion" else "billion"
        return {
            "metric": req["metric"],
            "period": req["period"],
            "value": digits,
            "scale": scale,
            "basis": req.get("basis"),
            "_rows": got[1],
        }

    # roles

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        role, area = role_of(messages)
        tasks = blocks(messages, "task")
        task: dict[str, Any] = tasks[-1] if tasks else {"required": [], "company": ""}
        reqs: list[dict[str, Any]] = [dict(r) for r in task.get("required", [])]
        if role == "specialist" and area in AREAS:
            reqs = [r for r in reqs if r["metric"] in AREAS[area]]
        rows = rows_seen(messages)
        fetched = {r["metric"] for r in rows.get(("__fetched__", ""), [])}
        tool_names = {t.name for t in tools}

        if (
            role in ("analyst", "specialist", "debater", "reviewer", "referencer")
            and "get_facts" in tool_names
        ):
            need = sorted({m for r in reqs for m, _ in operands(r["metric"], r["period"])})
            missing = [m for m in need if m not in fetched]
            if missing:
                calls = [
                    ToolCall(
                        id=f"call_{i}_{m}",
                        name="get_facts",
                        arguments={"company": task.get("company", ""), "metric": m},
                    )
                    for i, m in enumerate(missing)
                ]
                return self._reply(messages, "", calls)

        drafts = [d for d in blocks(messages, "draft") if isinstance(d, dict)]
        if role == "referencer":
            if "get_facts" in tool_names:
                return self._reply(messages, "DONE")
            return self._reply(messages, self._v6(task, reqs, rows, params))
        figures: list[dict[str, Any]]
        if role == "aggregator" and drafts:
            figures = self._merge(drafts, reqs, majority=True)
        elif role == "debater" and drafts:
            own = [
                f
                for req in reqs
                if (f := self.figure(rows, req, self._slip(params, task, role + area, req)))
            ]
            figures = self._merge([*drafts, {"figures": own}], reqs, majority=True)
        elif role == "reviewer" and drafts:
            figures = self._review(drafts[-1], rows)
        elif role == "reviser" and drafts:
            reports = blocks(messages, "report")
            figures = self._revise(drafts[-1], reports[-1] if reports else [])
        else:
            figures = []
            for req in reqs:
                f = self.figure(rows, req, self._slip(params, task, role + area, req))
                if f is not None:
                    figures.append(f)
        return self._reply(messages, self._answer(task, figures))

    def _merge(
        self, drafts: list[dict[str, Any]], reqs: list[dict[str, Any]], majority: bool
    ) -> list[dict[str, Any]]:
        out = []
        for req in reqs:
            cands = [
                f
                for d in drafts
                for f in d.get("figures", [])
                if f.get("metric") == req["metric"]
                and f.get("period") == req["period"]
                and f.get("basis") == req.get("basis")
            ]
            if not cands:
                continue
            if majority:
                counts: dict[tuple[str, str], int] = {}
                for f in cands:
                    k = (f["value"], f["scale"])
                    counts[k] = counts.get(k, 0) + 1
                best = max(counts.values())
                pick = next(f for f in cands if counts[(f["value"], f["scale"])] == best)
            else:
                pick = cands[0]
            out.append(dict(pick))
        return out

    def _review(
        self, draft: dict[str, Any], rows: dict[tuple[str, str], list[dict[str, Any]]]
    ) -> list[dict[str, Any]]:
        out = []
        for f in draft.get("figures", []):
            req = {"metric": f["metric"], "period": f["period"], "basis": f.get("basis")}
            good = self.figure(rows, req, None)
            if good is None:
                out.append(f)
                continue
            plausible = set()
            for basis in ("first_reported", "restated"):
                for period in (f["period"], parse_period(f["period"]).prior().label):
                    g = self.figure(rows, {**req, "basis": basis, "period": period}, None)
                    if g is not None:
                        plausible.add((g["value"], g["scale"]))
            out.append(f if (f["value"], f["scale"]) in plausible else good)
        return out

    def _revise(self, draft: dict[str, Any], report: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        flagged = {
            (r["metric"], r["period"]): r
            for r in report
            if r.get("status") == "contradicted" and r.get("expected") is not None
        }
        for f in draft.get("figures", []):
            r = flagged.get((f["metric"], f["period"]))
            if r is None:
                out.append(f)
                continue
            try:
                expected = Decimal(str(r["expected"]))
            except InvalidOperation:
                out.append(f)
                continue
            digits, scale = format_value(expected, f["metric"])
            out.append({**f, "value": digits, "scale": scale})
        return out

    def _answer(self, task: dict[str, Any], figures: list[dict[str, Any]]) -> str:
        company = task.get("company", "")
        lines = [f"Figures for {company}, from its filings."]
        clean = []
        for f in figures:
            lines.append(sentence(f["metric"], f["period"], f["value"], f["scale"], f.get("basis")))
            clean.append({k: v for k, v in f.items() if not k.startswith("_")})
        body = {"prose": " ".join(lines), "figures": clean}
        return "```json\n" + json.dumps(body) + "\n```"

    def _v6(
        self,
        task: dict[str, Any],
        reqs: list[dict[str, Any]],
        rows: dict[tuple[str, str], list[dict[str, Any]]],
        params: Params,
    ) -> str:
        prose = [f"Figures for {task.get('company', '')}, from its filings."]
        figs = []
        for i, req in enumerate(reqs, start=1):
            slip = self._slip(params, task, "referencer", req)
            slip = slip if slip in ("other_period", "old_version") else None
            got = self.value(rows, req, slip) or self.value(rows, req, None)
            if got is None:
                continue
            key = f"f{i}"
            _, scale = format_value(got[0], req["metric"])
            source: dict[str, Any]
            if req["metric"] in METRICS:
                source = {"row": got[1][0]}
            else:
                op = "growth" if DERIVED[req["metric"]].denominator is None else "ratio"
                source = {"op": op, "rows": got[1]}
            figs.append(
                {
                    "key": key,
                    "metric": req["metric"],
                    "period": req["period"],
                    "scale": scale,
                    "basis": req.get("basis"),
                    "source": source,
                }
            )
            label = req["metric"].replace("_", " ")
            prose.append(f"The {label} for {req['period']} was {{{key}}}.")
        return json.dumps({"prose": " ".join(prose), "figures": figs})

    def _reply(
        self, messages: Sequence[Message], content: str, calls: list[ToolCall] | None = None
    ) -> Completion:
        msg = Message(role="assistant", content=content, tool_calls=calls or [])
        return Completion(
            message=msg,
            usage=Usage(
                input_tokens=approx_tokens(messages_text(messages)),
                output_tokens=approx_tokens(messages_text([msg])),
            ),
            finish_reason="tool_calls" if calls else "stop",
            model=self.name,
        )
