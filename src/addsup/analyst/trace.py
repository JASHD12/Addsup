"""Traces as JSON lines with OpenTelemetry attributes (T210), and a page for one answer.

One span per agent run, model call and tool call. Attribute names follow the OpenTelemetry
semantic conventions for generative AI (``gen_ai.*``); our own fields are ``addsup.*``.
A trace file can be read back and rendered as a self-contained HTML page.
"""

from __future__ import annotations

import html
import json
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Span:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    start_ns: int
    end_ns: int = 0
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    status: str = "OK"

    def set(self, **attrs: Any) -> None:
        for k, v in attrs.items():
            self.attributes[k.replace("__", ".")] = v

    def event(self, name: str, **attrs: Any) -> None:
        self.events.append({"name": name, "time_ns": time.time_ns(), "attributes": attrs})

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "start_time_unix_nano": self.start_ns,
            "end_time_unix_nano": self.end_ns,
            "attributes": self.attributes,
            "events": self.events,
            "status": self.status,
        }


class Tracer:
    """Collects the spans of one answer; ``write`` appends them to a JSONL file."""

    def __init__(self, record_content: bool = True, **resource: Any):
        self.trace_id = secrets.token_hex(16)
        self.spans: list[Span] = []
        self._stack: list[Span] = []
        self.record_content = record_content
        self.resource = {k.replace("__", "."): v for k, v in resource.items()}

    @contextmanager
    def span(self, name: str, **attrs: Any) -> Iterator[Span]:
        parent = self._stack[-1].span_id if self._stack else None
        s = Span(self.trace_id, secrets.token_hex(8), parent, name, time.time_ns())
        s.set(**attrs)
        self._stack.append(s)
        try:
            yield s
        except BaseException as e:
            s.status = f"ERROR: {type(e).__name__}: {e}"
            raise
        finally:
            s.end_ns = time.time_ns()
            self._stack.pop()
            self.spans.append(s)

    def to_dicts(self) -> list[dict[str, Any]]:
        out = []
        for s in sorted(self.spans, key=lambda s: s.start_ns):
            d = s.to_dict()
            d["resource"] = self.resource
            out.append(d)
        return out

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            for d in self.to_dicts():
                fh.write(json.dumps(d, default=str) + "\n")


def read_trace(path: Path, trace_id: str | None = None) -> list[dict[str, Any]]:
    spans = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if trace_id is not None:
        spans = [s for s in spans if s["trace_id"] == trace_id]
    return spans


def render_page(spans: list[dict[str, Any]], title: str = "One answer, step by step") -> str:
    """A self-contained HTML page: each span indented under its parent, with its content."""
    children: dict[str | None, list[dict[str, Any]]] = {}
    for s in spans:
        children.setdefault(s.get("parent_span_id"), []).append(s)
    for v in children.values():
        v.sort(key=lambda s: s["start_time_unix_nano"])
    ids = {s["span_id"] for s in spans}
    roots = [s for s in spans if s.get("parent_span_id") not in ids]
    roots.sort(key=lambda s: s["start_time_unix_nano"])
    esc = html.escape
    parts = [
        "<!doctype html><html lang='en'><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>{esc(title)}</title>",
        "<style>body{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:1rem auto;"
        "padding:0 1rem}details{border-left:2px solid #999;margin:.3rem 0 .3rem .6rem;"
        "padding-left:.6rem}summary{cursor:pointer}pre{white-space:pre-wrap;background:#f4f4f4;"
        "padding:.5rem;overflow-x:auto}.err{color:#a00}</style>",
        f"<h1>{esc(title)}</h1>",
    ]

    def walk(s: dict[str, Any]) -> None:
        a = s.get("attributes", {})
        ms = (s["end_time_unix_nano"] - s["start_time_unix_nano"]) / 1e6
        bits = [s["name"]]
        for k in ("gen_ai.agent.name", "gen_ai.tool.name", "gen_ai.request.model"):
            if k in a:
                bits.append(str(a[k]))
        tok = a.get("gen_ai.usage.input_tokens"), a.get("gen_ai.usage.output_tokens")
        if tok[0] is not None:
            bits.append(f"{tok[0]} in / {tok[1]} out")
        bits.append(f"{ms:.0f} ms")
        err = "" if s.get("status", "OK") == "OK" else f" <span class=err>{esc(s['status'])}</span>"
        parts.append(f"<details open><summary>{esc(' · '.join(bits))}{err}</summary>")
        for e in s.get("events", []):
            text = json.dumps(e.get("attributes", {}), indent=1, ensure_ascii=False)
            parts.append(f"<div>{esc(e['name'])}</div><pre>{esc(text)}</pre>")
        for c in children.get(s["span_id"], []):
            walk(c)
        parts.append("</details>")

    for r in roots:
        walk(r)
    parts.append("</html>")
    return "\n".join(parts)
