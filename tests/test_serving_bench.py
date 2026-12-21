"""T603 to T606: the bench harness, offline against the fake server and the fake model."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from addsup.analyst.fake import FakeModel
from addsup.analyst.gateway import Completion, Message, Params, ToolSpec
from addsup.analyst.question import demo_questions
from addsup.service import Service
from addsup.serving.bench import (
    cost_per_1000,
    dialect,
    end_to_end,
    exact_copy,
    knee,
    output_valid,
    percentile,
    replay,
    summarise,
)
from addsup.serving.replay import REF_SCHEMA, Request, shape
from addsup.serving.wrapper import create_wrapper
from tests.fake_llm_server import fake_app, serve

TOOLS = [{"type": "function", "function": {"name": "get_facts", "parameters": {}}}]


def req(i: int, company: str = "EXMP", **kw: Any) -> Request:
    base: dict[str, Any] = {
        "id": f"r{i}",
        "company": company,
        "arm": "V1",
        "question_id": "q",
        "step": i,
        "messages": [{"role": "user", "content": "hi"}],
        "tools": [],
        "params": {"temperature": 0.0},
        "prompt_chars": 20,
    }
    base.update(kw)
    return Request(**base)


def test_percentile_and_knee_and_cost() -> None:
    assert percentile([], 50) is None
    xs = [float(i) for i in range(1, 101)]
    assert percentile(xs, 50) == 50.0
    assert percentile(xs, 95) == 95.0
    assert percentile(xs, 99) == 99.0
    pts = [
        {"concurrency": 1, "good_per_hour": 10.0},
        {"concurrency": 8, "good_per_hour": 40.0},
        {"concurrency": 4, "good_per_hour": 30.0},
        {"concurrency": 16, "good_per_hour": 25.0},
    ]
    assert knee(pts) == 8
    assert knee([]) is None
    assert cost_per_1000(None, 0.5) is None
    assert cost_per_1000(100.0, 0.5) == pytest.approx(5.0)


def test_dialect_moves_the_grammar_for_llamacpp() -> None:
    r = req(0, params={"grammar": "root ::= x"})
    body = r.openai_body("m")
    assert dialect(body, "vllm")["structured_outputs"] == {"grammar": "root ::= x"}
    lc = dialect(body, "llamacpp")
    assert lc["grammar"] == "root ::= x" and "structured_outputs" not in lc
    with pytest.raises(ValueError):
        dialect(body, "tgi")


def test_constraint_overrides_only_constrained_steps() -> None:
    r = req(0, params={"grammar": "root ::= x"})
    assert "structured_outputs" not in r.openai_body("m", constraint="free")
    js = r.openai_body("m", constraint="json")
    assert js["response_format"]["json_schema"]["schema"] == REF_SCHEMA
    assert r.openai_body("m", constraint="grammar")["structured_outputs"]
    plain = req(1)
    assert "response_format" not in plain.openai_body("m", constraint="json")
    with pytest.raises(ValueError):
        r.openai_body("m", constraint="regex")


def test_output_valid() -> None:
    tool = req(0, tools=TOOLS)
    assert output_valid(tool, "", [{"name": "get_facts", "arguments": '{"metric": "x"}'}])
    assert not output_valid(tool, "", [{"name": "rm", "arguments": "{}"}])
    assert not output_valid(tool, "", [{"name": "get_facts", "arguments": "{bad"}])
    assert not output_valid(tool, "", [{"name": "get_facts", "arguments": "[1]"}])
    answer = json.dumps({"prose": "Revenue was 10.", "figures": []})
    assert output_valid(tool, answer, [])
    assert not output_valid(tool, "I think so", [])
    constrained = req(1, params={"grammar": "g"})
    assert not output_valid(constrained, "no object", [])
    assert output_valid(req(2), "free text step", [])


def test_replay_times_tokens_and_counts() -> None:
    reqs = [req(i, company="EXMP" if i % 2 else "SMPL") for i in range(6)]
    with serve(fake_app(words=8, delay=0.01)) as url:
        samples, wall = replay(f"{url}/v1", "m", shape(reqs, "burst"), concurrency=3)
    s = summarise(samples, wall)
    assert s["requests"] == 6 and s["ok"] == 6 and s["invalid"] == 0
    assert s["output_tokens"] == 48
    assert all(x.ttft is not None and len(x.gaps) == 7 for x in samples)
    assert s["ttft_s"]["p50"] is not None and s["between_tokens_s"]["p99"] is not None
    assert s["tokens_per_second"] > 0 and s["good_per_hour"] > 0


def test_replay_records_timeouts_and_overload() -> None:
    slow = fake_app(words=40, delay=0.05)
    with serve(slow) as url:
        samples, _ = replay(f"{url}/v1", "m", [req(0)], deadline_s=0.3)
    assert samples[0].status == "timeout"

    up = fake_app(words=20, delay=0.05)
    with serve(up) as upstream, serve(create_wrapper(upstream, max_active=1, max_waiting=0)) as url:
        samples, wall = replay(f"{url}/v1", "m", [req(i) for i in range(4)], concurrency=4)
    s = summarise(samples, wall)
    assert s["overload"] >= 1 and s["ok"] >= 1


def tool_app() -> FastAPI:
    app = FastAPI()

    @app.post("/v1/chat/completions")
    async def chat() -> StreamingResponse:
        async def gen() -> AsyncIterator[bytes]:
            parts = [
                {"index": 0, "id": "c0", "function": {"name": "get_facts", "arguments": ""}},
                {"index": 0, "function": {"arguments": '{"metric": '}},
                {"index": 0, "function": {"arguments": '"revenue"}'}},
            ]
            for p in parts:
                chunk = {"choices": [{"delta": {"tool_calls": [p]}, "index": 0}]}
                yield f"data: {json.dumps(chunk)}\n\n".encode()
            yield b"data: [DONE]\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


def test_replay_assembles_streamed_tool_calls() -> None:
    with serve(tool_app()) as url:
        samples, _ = replay(f"{url}/v1", "m", [req(0, tools=TOOLS)])
    s = samples[0]
    assert s.status == "ok" and s.valid
    assert s.tool_calls == [{"name": "get_facts", "arguments": '{"metric": "revenue"}'}]
    assert s.output_tokens == 3, "without usage, chunks are counted"


def test_exact_copy() -> None:
    texts = ['{"value": "21450000000", "eps": "11.93"}']
    assert exact_copy("21,450,000,000", "one", texts)
    assert exact_copy("21.45", "billion", texts)
    assert exact_copy("$11.93", "one", texts)
    assert not exact_copy("21.5", "billion", texts), "rounded"
    assert not exact_copy("21.54", "billion", texts), "a slip"
    assert not exact_copy("n/a", "one", texts)


@pytest.fixture(scope="module")
def svc() -> Service:
    return Service.load("demo")


def test_end_to_end_counts_good_answers(svc: Service) -> None:
    qs = [q for q in demo_questions() if q.id in {"demo-exmp-two", "demo-smpl-bal"}]
    clean = end_to_end(FakeModel(error_rate=0.0), svc, qs, concurrency=2, hourly_price=0.5)
    assert clean["good"] == 2 and clean["contradicted_share"] == 0
    assert clean["valid_tool_call_share"] == 1.0
    assert clean["exact_copy_share"] is not None and clean["exact_copy_share"] > 0
    assert clean["cost_per_1000_good"] is not None
    dirty = end_to_end(FakeModel(error_rate=1.0), svc, qs)
    assert dirty["good"] < 2 and dirty["contradicted_share"] > 0


class SlowModel:
    """The fake model behind a clock that advances 10 seconds per call."""

    def __init__(self) -> None:
        self.inner = FakeModel(error_rate=0.0)

    @property
    def name(self) -> str:
        return "slow"

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        import time

        time.sleep(0.05)
        return self.inner.complete(messages, tools, params)


def test_end_to_end_late_answers_are_not_good(svc: Service) -> None:
    qs = [q for q in demo_questions() if q.id == "demo-exmp-two"]
    late = end_to_end(SlowModel(), svc, qs, deadline_s=0.01)
    assert late["good"] == 0 and late["timeouts"] == 1


def test_script_records_and_measures(tmp_path: Path) -> None:
    import importlib.util

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("serving_script", root / "scripts/serving.py")
    assert spec and spec.loader
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    replay_file = tmp_path / "replay.jsonl"
    assert script.main(["record", "--model", "fake:0", "--out", str(replay_file)]) == 0
    assert replay_file.exists()
    rec = tmp_path / "records"
    with serve(fake_app(words=4, delay=0.0)) as url:
        common = ["--url", f"{url}/v1", "--model", "m", "--records", str(rec)]
        assert (
            script.main(
                [
                    "replay",
                    *common,
                    "--replay",
                    str(replay_file),
                    "--shape",
                    "burst",
                    "--concurrency",
                    "4",
                    "--setting",
                    "config=fp16",
                    "--limit",
                    "6",
                ]
            )
            == 0
        )
        assert (
            script.main(
                [
                    "capacity",
                    *common,
                    "--replay",
                    str(replay_file),
                    "--shape",
                    "burst",
                    "--levels",
                    "1,2",
                    "--buckets",
                    "short",
                    "--limit",
                    "4",
                ]
            )
            == 0
        )
    assert script.main(["e2e", "--url", "x", "--model", "fake:0", "--records", str(rec)]) == 0
    kinds = sorted(p.parent.name for p in rec.glob("*/*.json"))
    assert kinds == ["serving-capacity", "serving-e2e", "serving-replay"]
    with pytest.raises(SystemExit):
        script.main(["e2e", "--url", "x", "--model", "fake:0", "--setting", "novalue"])
