"""The serving measurements of Study 3 (T603 to T606).

Two kinds of run:

- **Replay** (``replay``): the recorded requests (T601) streamed to an OpenAI-compatible
  endpoint at a set concurrency, honouring each request's arrival time. Measures time to
  first token, time between tokens, tokens per second, invalid outputs (a tool call that
  names no offered tool or whose arguments are not a JSON object; an answer step that does
  not parse), timeouts and overload answers. Good requests per hour count requests that
  finished in time with a valid output.
- **End to end** (``end_to_end``): whole questions through an arm (V1 by default) against
  the served model, scored by the checker. A good answer finished within the deadline and
  has no contradicted number. Precision (T603) also reads the share of stated figures that
  are exact copies of a number in a tool result, and the share of valid tool calls.

Cost per 1,000 good answers is the hourly price of the card divided by good answers per
hour, times 1,000. The hourly price is a public list price given on the command line and
named in the record; the runs themselves use free hours (rule 7).

Percentiles use the nearest-rank method on the observed values. Nothing here decides a
hypothesis: the records feed ``study/analysis`` like the other studies.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import shutil
import subprocess
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from addsup.analyst.answer import AnswerError, parse_answer
from addsup.analyst.arms import ArmContext, run_arm
from addsup.analyst.arms.v6 import RenderError, parse_ref_answer
from addsup.analyst.gateway import Completion, Message, Model, Params, ToolSpec
from addsup.analyst.question import Question
from addsup.analyst.score import score
from addsup.service import Service
from addsup.serving.replay import Request

ENGINES = ("vllm", "llamacpp")


# streaming one request


@dataclass
class Sample:
    id: str
    company: str
    status: str  # ok | timeout | overload | error
    start: float
    ttft: float | None = None
    gaps: list[float] = field(default_factory=list)
    total: float = 0.0
    output_tokens: int = 0
    prompt_tokens: int = 0
    content: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    valid: bool = False
    error: str = ""


def dialect(body: dict[str, Any], engine: str) -> dict[str, Any]:
    """Move the output constraint to where the engine reads it.

    vLLM reads ``structured_outputs.grammar``; the llama.cpp server reads a top-level
    ``grammar``. Both read ``response_format`` with a JSON schema.
    """
    if engine not in ENGINES:
        raise ValueError(engine)
    out = dict(body)
    if engine == "llamacpp" and "structured_outputs" in out:
        out["grammar"] = out.pop("structured_outputs")["grammar"]
    return out


def output_valid(req: Request, content: str, calls: Sequence[dict[str, Any]]) -> bool:
    """A tool call must name an offered tool with a JSON object of arguments; an answer
    step must parse (a reference answer on a constrained step, an answer otherwise)."""
    if calls:
        offered = {t["function"]["name"] for t in req.tools}
        for c in calls:
            if c.get("name") not in offered:
                return False
            try:
                args = json.loads(c.get("arguments") or "{}")
            except json.JSONDecodeError:
                return False
            if not isinstance(args, dict):
                return False
        return True
    if req.constrained:
        try:
            parse_ref_answer(content)
        except RenderError:
            return False
        return True
    if req.tools:
        # A step that offered tools may end with an answer; anything else is invalid.
        try:
            parse_answer(content)
        except AnswerError:
            return False
        return True
    return bool(content.strip())


def _merge_tool_delta(calls: list[dict[str, Any]], delta: list[dict[str, Any]]) -> None:
    for d in delta:
        i = int(d.get("index", len(calls)))
        while len(calls) <= i:
            calls.append({"name": "", "arguments": ""})
        fn = d.get("function") or {}
        if fn.get("name"):
            calls[i]["name"] += fn["name"]
        if fn.get("arguments"):
            calls[i]["arguments"] += fn["arguments"]


async def stream_one(
    client: httpx.AsyncClient,
    url: str,
    req: Request,
    body: dict[str, Any],
    deadline_s: float,
    clock: Callable[[], float] = time.perf_counter,
) -> Sample:
    """Send one streamed request and time every content or tool-call chunk."""
    s = Sample(id=req.id, company=req.company, status="error", start=clock())
    last: float | None = None
    events = 0

    async def consume() -> None:
        nonlocal last, events
        async with client.stream("POST", url, json=body) as resp:
            if resp.status_code == 503:
                s.status = "overload"
                return
            if resp.status_code == 504:
                s.status = "timeout"
                return
            if resp.status_code >= 400:
                s.error = f"HTTP {resp.status_code}"
                return
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                if chunk.get("error"):
                    s.status = "timeout" if "deadline" in str(chunk["error"]) else "error"
                    s.error = str(chunk["error"])[:200]
                    return
                usage = chunk.get("usage") or {}
                if usage:
                    s.output_tokens = int(usage.get("completion_tokens", 0))
                    s.prompt_tokens = int(usage.get("prompt_tokens", 0))
                for ch in chunk.get("choices") or []:
                    delta = ch.get("delta") or {}
                    got = False
                    if delta.get("content"):
                        s.content += delta["content"]
                        got = True
                    if delta.get("tool_calls"):
                        _merge_tool_delta(s.tool_calls, delta["tool_calls"])
                        got = True
                    if got:
                        now = clock()
                        if last is None:
                            s.ttft = now - s.start
                        else:
                            s.gaps.append(now - last)
                        last = now
                        events += 1
            s.status = "ok"

    try:
        await asyncio.wait_for(consume(), timeout=deadline_s)
    except TimeoutError:
        s.status = "timeout"
    except (httpx.HTTPError, json.JSONDecodeError) as e:
        s.status, s.error = "error", str(e)[:200]
    s.total = clock() - s.start
    if s.status == "ok":
        s.output_tokens = s.output_tokens or events
        s.valid = output_valid(req, s.content, s.tool_calls)
    return s


async def _replay(
    url: str,
    model: str,
    requests: Sequence[Request],
    concurrency: int,
    deadline_s: float,
    engine: str,
    constraint: str | None,
    time_scale: float,
    client: httpx.AsyncClient | None,
) -> list[Sample]:
    sem = asyncio.Semaphore(concurrency)
    own = client is None
    http = client or httpx.AsyncClient(timeout=httpx.Timeout(deadline_s + 5))
    t0 = time.perf_counter()

    async def one(r: Request) -> Sample:
        wait = t0 + r.arrival * time_scale - time.perf_counter()
        if wait > 0:
            await asyncio.sleep(wait)
        async with sem:
            body = dialect(r.openai_body(model, stream=True, constraint=constraint), engine)
            return await stream_one(http, url, r, body, deadline_s)

    try:
        return list(await asyncio.gather(*(one(r) for r in requests)))
    finally:
        if own:
            await http.aclose()


def replay(
    base_url: str,
    model: str,
    requests: Sequence[Request],
    concurrency: int = 1,
    deadline_s: float = 120.0,
    engine: str = "vllm",
    constraint: str | None = None,
    time_scale: float = 1.0,
    client: httpx.AsyncClient | None = None,
) -> tuple[list[Sample], float]:
    """Replay ``requests``; returns the samples and the wall time in seconds."""
    url = base_url.rstrip("/") + "/chat/completions"
    start = time.perf_counter()
    samples = asyncio.run(
        _replay(
            url, model, requests, concurrency, deadline_s, engine, constraint, time_scale, client
        )
    )
    return samples, time.perf_counter() - start


# summaries


def percentile(values: Sequence[float], q: float) -> float | None:
    """Nearest-rank percentile, ``q`` in 0..100."""
    if not values:
        return None
    xs = sorted(values)
    k = max(1, math.ceil(q / 100 * len(xs)))
    return xs[k - 1]


def spread(values: Sequence[float]) -> dict[str, float | None]:
    return {f"p{q}": percentile(values, q) for q in (50, 95, 99)}


def summarise(samples: Sequence[Sample], wall_s: float) -> dict[str, Any]:
    ok = [s for s in samples if s.status == "ok"]
    good = [s for s in ok if s.valid]
    out_tokens = sum(s.output_tokens for s in ok)
    return {
        "requests": len(samples),
        "ok": len(ok),
        "timeouts": sum(s.status == "timeout" for s in samples),
        "overload": sum(s.status == "overload" for s in samples),
        "errors": sum(s.status == "error" for s in samples),
        "invalid": len(ok) - len(good),
        "ttft_s": spread([s.ttft for s in ok if s.ttft is not None]),
        "between_tokens_s": spread([g for s in ok for g in s.gaps]),
        "tokens_per_second": out_tokens / wall_s if wall_s > 0 else None,
        "output_tokens": out_tokens,
        "wall_s": wall_s,
        "good": len(good),
        "good_per_hour": len(good) / wall_s * 3600 if wall_s > 0 else None,
    }


def cost_per_1000(good_per_hour: float | None, hourly_price: float) -> float | None:
    if not good_per_hour:
        return None
    return hourly_price / good_per_hour * 1000


def knee(points: Sequence[dict[str, Any]], key: str = "good_per_hour") -> int | None:
    """The concurrency at which ``key`` peaks (the first, on ties)."""
    best: tuple[float, int] | None = None
    for p in sorted(points, key=lambda p: int(p["concurrency"])):
        v = p.get(key)
        if v is None:
            continue
        if best is None or float(v) > best[0]:
            best = (float(v), int(p["concurrency"]))
    return best[1] if best else None


# end to end


NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SCALES = {"one": 1, "thousand": 10**3, "million": 10**6, "billion": 10**9}


def _numbers(text: str) -> set[Decimal]:
    out = set()
    for m in NUMBER.findall(text):
        try:
            out.add(Decimal(m.replace(",", "")).normalize())
        except InvalidOperation:
            continue
    return out


def exact_copy(value: str, scale: str, tool_texts: Iterable[str]) -> bool:
    """True when the figure, read at its scale, equals a number in a tool result exactly.

    21.45 billion copies 21450000000; 21.5 billion (rounded) and 21.54 (a slip) do not.
    Signs, commas and currency marks are ignored. Growth and ratio figures are computed,
    not copied, and count as not copied.
    """
    found = _numbers(value)
    if not found:
        return False
    v = (max(found) * SCALES.get(scale, 1)).normalize()
    return any(v in _numbers(t) for t in tool_texts)


@dataclass
class WatchModel:
    """Counts tool calls and keeps the tool results the model was shown."""

    inner: Model
    calls: int = 0
    valid_calls: int = 0
    tool_texts: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.inner.name

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        self.tool_texts = [m.content for m in messages if m.role == "tool"]
        out = self.inner.complete(messages, tools, params)
        offered = {t.name for t in tools}
        for c in out.message.tool_calls:
            self.calls += 1
            if c.name in offered and "_unparsed" not in c.arguments:
                self.valid_calls += 1
        return out


@dataclass
class Answered:
    question_id: str
    status: str
    seconds: float
    in_time: bool
    stated: int
    contradicted: int
    copies: int
    tool_calls: int
    valid_tool_calls: int
    good: bool


def answer_one(
    model: Model,
    service: Service,
    q: Question,
    arm: str,
    deadline_s: float,
    cap: int,
    clock: Callable[[], float] = time.perf_counter,
) -> Answered:
    watch = WatchModel(model)
    t = clock()
    try:
        res = run_arm(arm, ArmContext(model=watch, service=service, cap=cap), q)
    except Exception as e:  # a crashed answer is not a good answer
        return Answered(q.id, f"error: {e}"[:120], clock() - t, False, 0, 0, 0, 0, 0, False)
    took = clock() - t
    sc, _ = score(service, q, res)
    figures = res.answer.figures if res.answer else []
    copies = sum(exact_copy(f.value, f.scale, watch.tool_texts) for f in figures)
    in_time = took <= deadline_s
    return Answered(
        question_id=q.id,
        status=res.status,
        seconds=took,
        in_time=in_time,
        stated=sc.stated,
        contradicted=sc.contradicted,
        copies=copies,
        tool_calls=watch.calls,
        valid_tool_calls=watch.valid_calls,
        good=res.status == "ok" and in_time and sc.contradicted == 0,
    )


def end_to_end(
    model: Model,
    service: Service,
    questions: Sequence[Question],
    arm: str = "V1",
    concurrency: int = 1,
    deadline_s: float = 300.0,
    cap: int = 12_000,
    hourly_price: float = 0.0,
) -> dict[str, Any]:
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        rows = list(
            pool.map(lambda q: answer_one(model, service, q, arm, deadline_s, cap), questions)
        )
    wall = time.perf_counter() - start
    stated = sum(r.stated for r in rows)
    calls = sum(r.tool_calls for r in rows)
    good = sum(r.good for r in rows)
    gph = good / wall * 3600 if wall > 0 else None
    return {
        "arm": arm,
        "concurrency": concurrency,
        "questions": len(rows),
        "good": good,
        "timeouts": sum(not r.in_time for r in rows),
        "invalid": sum(r.status not in ("ok",) for r in rows),
        "contradicted_share": (sum(r.contradicted for r in rows) / stated) if stated else None,
        "exact_copy_share": (sum(r.copies for r in rows) / stated) if stated else None,
        "valid_tool_call_share": (sum(r.valid_tool_calls for r in rows) / calls) if calls else None,
        "answer_s": spread([r.seconds for r in rows]),
        "wall_s": wall,
        "good_per_hour": gph,
        "hourly_price": hourly_price,
        "cost_per_1000_good": cost_per_1000(gph, hourly_price),
        "rows": [asdict(r) for r in rows],
    }


# the card


def gpu_memory_mb() -> list[int] | None:
    """Memory in use per GPU from nvidia-smi, or None without one."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    vals = [int(x) for x in out.split() if x.strip().isdigit()]
    return vals or None


def gpu_name() -> str | None:
    """The card's name from nvidia-smi, for the record (rule 13: on which GPU)."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    names = sorted({x.strip() for x in out.splitlines() if x.strip()})
    return ", ".join(names) or None
