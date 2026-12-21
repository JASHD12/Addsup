"""M2: gateway, cap, cache, tools, arms, traces, runner and Inspect tasks, all offline."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from addsup.analyst.answer import Answer, AnswerError, Figure, parse_answer, unlisted
from addsup.analyst.arms import ARMS, ArmContext, run_arm
from addsup.analyst.arms.base import prompt_hashes
from addsup.analyst.arms.review import shuffle_verdicts
from addsup.analyst.arms.v6 import RefAnswer, RenderError, digits_ok, grammar, render
from addsup.analyst.arms.vote import majority
from addsup.analyst.budget import Budget, BudgetExceeded, CachedModel, MeteredModel, cache_key
from addsup.analyst.fake import FakeModel
from addsup.analyst.gateway import Message, OpenAICompatible, Params, ToolCall
from addsup.analyst.question import demo_questions, make_question
from addsup.analyst.score import score
from addsup.analyst.tools import SPECS, Tools, calc
from addsup.analyst.trace import Tracer, read_trace, render_page
from addsup.facts.model import parse_as_of
from addsup.service import Service

QS = {q.id: q for q in demo_questions()}


@pytest.fixture(scope="module")
def svc() -> Service:
    return Service.load("demo")


# gateway


def test_openai_adapter_sends_tools_thinking_and_grammar() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "m",
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "c1",
                                    "function": {
                                        "name": "calc",
                                        "arguments": '{"expression": "1+1"}',
                                    },
                                }
                            ],
                        },
                    }
                ],
                "usage": {"prompt_tokens": 11, "completion_tokens": 3},
            },
        )

    model = OpenAICompatible(
        "http://gpu.invalid/v1",
        "m",
        "abc",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    out = model.complete(
        [Message(role="user", content="hi")], SPECS, Params(thinking=True, grammar="root ::= x")
    )
    assert seen["chat_template_kwargs"] == {"enable_thinking": True}
    assert seen["structured_outputs"] == {"grammar": "root ::= x"}
    assert [t["function"]["name"] for t in seen["tools"]] == [s.name for s in SPECS]
    assert out.message.tool_calls == [
        ToolCall(id="c1", name="calc", arguments={"expression": "1+1"})
    ]
    assert out.usage.total == 14
    assert model.name == "m@abc"


def test_openai_adapter_raises_on_http_error() -> None:
    from addsup.analyst.gateway import ModelError

    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500, text="x")))
    with pytest.raises(ModelError):
        OpenAICompatible("http://x.invalid/v1", "m", client=client).complete([], [], Params())


# cap and cache


def test_cap_stops_a_run(svc: Service) -> None:
    ctx = ArmContext(model=FakeModel(error_rate=0.0), service=svc, cap=400)
    r = run_arm("V1", ctx, QS["demo-exmp-key"])
    assert r.status == "over_cap"
    assert r.answer is None
    assert r.tokens <= 400
    s, verdicts = score(svc, QS["demo-exmp-key"], r)
    assert s.status == "over_cap" and verdicts == []
    root = [t for t in r.trace if t["parent_span_id"] is None]
    assert root and root[0]["status"].startswith("ERROR: BudgetExceeded")


def test_metered_model_shrinks_max_tokens() -> None:
    seen: list[int | None] = []

    class Spy(FakeModel):
        def complete(self, messages: Any, tools: Any, params: Params) -> Any:
            seen.append(params.max_tokens)
            return super().complete(messages, tools, params)

    budget = Budget(cap=100)
    m = MeteredModel(Spy(), budget)
    m.complete([Message(role="user", content="x" * 40)], [], Params(max_tokens=1000))
    assert seen[0] is not None and seen[0] < 100
    budget.spent = 100
    with pytest.raises(BudgetExceeded):
        m.complete([Message(role="user", content="x")], [], Params())


def test_cache_hits_are_charged_to_the_cap(tmp_path: Path) -> None:
    msgs = [Message(role="user", content="hello " * 20)]
    fresh, hit = Budget(cap=10_000), Budget(cap=10_000)
    first = MeteredModel(CachedModel(FakeModel(), tmp_path), fresh).complete(msgs, [], Params())
    again = MeteredModel(CachedModel(FakeModel(), tmp_path), hit).complete(msgs, [], Params())
    assert not first.cached and again.cached
    assert hit.spent == fresh.spent > 0


def test_cache_hits_and_keys(tmp_path: Path) -> None:
    inner = FakeModel()
    cached = CachedModel(inner, tmp_path)
    msgs = [Message(role="user", content="hello")]
    a = cached.complete(msgs, [], Params(seed=1))
    b = CachedModel(inner, tmp_path).complete(msgs, [], Params(seed=1))
    assert not a.cached and b.cached and a.message == b.message
    assert cache_key("m", msgs, [], Params(seed=1)) != cache_key("m", msgs, [], Params(seed=2))
    assert len(list(tmp_path.rglob("*.json"))) == 1


# tools


def test_calc_is_exact_and_refuses_code() -> None:
    assert calc("(61.2 - 55.1) / 55.1 * 100").quantize(Decimal("0.01")) == Decimal("11.07")
    assert calc("1,000 + 1") == Decimal(1001)
    for bad in ("__import__('os')", "x + 1", "2 ** 100", "1/0", "[1]"):
        with pytest.raises((ValueError, SyntaxError)):
            calc(bad)


def test_tools_respect_as_of(svc: Service) -> None:
    late = Tools(svc, parse_as_of("2026-12-01"))
    early = Tools(svc, parse_as_of("2024-01-01"))
    n_late = len(late.get_facts("EXMP", "revenue")["rows"])
    n_early = len(early.get_facts("EXMP", "revenue")["rows"])
    assert n_late > n_early
    cut = parse_as_of("2024-01-01")
    for f in early.list_filings("EXMP")["filings"]:
        assert f["accepted"] is None or f["accepted"] <= cut.isoformat()
    out = json.loads(
        late.call(
            ToolCall(id="1", name="get_facts", arguments={"company": "NOPE", "metric": "revenue"})
        )
    )
    assert "error" in out
    assert "error" in json.loads(late.call(ToolCall(id="2", name="rm", arguments={})))
    assert late.get_section("EXMP", "0000-bad", "mda")["error"]


def test_get_facts_period_filter(svc: Service) -> None:
    t = Tools(svc, None)
    rows = t.get_facts("EXMP", "eps_diluted", "FY2024")["rows"]
    assert rows and all(r["period"] == "FY2024" for r in rows)
    assert len({r["value"] for r in rows}) >= 2  # first reported and split-adjusted


# answers


def test_parse_answer_and_unlisted() -> None:
    body = {
        "prose": "Revenue was $61.2 billion and 7 other things in FY2024 10-K.",
        "figures": [{"metric": "revenue", "period": "FY2024", "value": "61.2", "scale": "billion"}],
    }
    text = "blah ```json\n" + json.dumps(body) + "\n```"
    a = parse_answer(text)
    assert a.figures[0].value == "61.2"
    assert [n.text for n in unlisted(a)] == ["7"]
    with pytest.raises(AnswerError):
        parse_answer("no json here")


# arms


@pytest.mark.parametrize("arm", list(ARMS))
def test_every_arm_finishes_offline(svc: Service, arm: str) -> None:
    ctx = ArmContext(model=FakeModel(error_rate=0.0), service=svc, cap=100_000)
    q = QS["demo-exmp-two"]
    r = run_arm(arm, ctx, q)
    assert r.status == "ok", r.extra
    s, _ = score(svc, q, r)
    assert s.contradicted == 0
    assert s.required_verified == s.required
    assert s.unlisted == 0
    assert r.trace, "every arm leaves a trace"


def test_v1t_dropped_without_thinking(svc: Service) -> None:
    ctx = ArmContext(model=FakeModel(), service=svc, thinking_available=False)
    assert run_arm("V1T", ctx, QS["demo-exmp-key"]).status == "dropped"


def test_v5_revises_only_when_flagged_and_placebo_harms(svc: Service) -> None:
    q = QS["demo-exmp-key"]
    clean = run_arm("V5", ArmContext(model=FakeModel(error_rate=0.0), service=svc, cap=100_000), q)
    assert clean.extra["revised"] is False
    noisy = ArmContext(model=FakeModel(error_rate=1.0), service=svc, cap=100_000)
    v5 = run_arm("V5", noisy, q)
    assert v5.extra["flagged"] > 0 and v5.extra["revised"] is True
    s5, _ = score(svc, q, v5)
    v1 = run_arm("V1", noisy, q)
    s1, _ = score(svc, q, v1)
    assert s5.contradicted < s1.contradicted


def test_shuffle_is_a_derangement() -> None:
    rows = [
        {
            "metric": m,
            "period": "FY2024",
            "value": "1",
            "status": s,
            "reason": s,
            "expected": None,
            "basis": None,
        }
        for m, s in [("a", "verified"), ("b", "contradicted"), ("c", "not_checkable")]
    ]
    out = shuffle_verdicts(rows, 3)
    assert [r["metric"] for r in out] == ["a", "b", "c"]
    assert all(o["status"] != r["status"] for o, r in zip(out, rows, strict=True))
    assert sorted(str(o["status"]) for o in out) == sorted(str(r["status"]) for r in rows)


def test_vote_majority_repairs_prose() -> None:
    def ans(v: str) -> Answer:
        return Answer(
            prose=f"Revenue for FY2024 was ${v} billion.",
            figures=[Figure(metric="revenue", period="FY2024", value=v, scale="billion")],
        )

    out, info = majority([ans("61.2"), ans("66.7"), ans("61.2")])
    assert out.figures[0].value == "61.2"
    out, _ = majority([ans("66.7"), ans("61.2"), ans("61.2")])
    assert out.prose == "Revenue for FY2024 was $61.2 billion."
    assert info["figures_voted"] == 1


# V6


def test_v6_digit_rule() -> None:
    assert digits_ok("In FY2024, per its 10-K, Q3 revenue was {f1}.")
    assert not digits_ok("Revenue was 61.2 billion in FY2024.")
    assert not digits_ok("Revenue rose {f1}, about 5%.")


def test_v6_render_and_wrong_reference(svc: Service) -> None:
    tools = Tools(svc, parse_as_of("2025-06-30"))
    rows = tools.get_facts("EXMP", "revenue")["rows"]
    by_period = {r["period"]: r["id"] for r in rows}
    ref = RefAnswer.model_validate(
        {
            "prose": "Revenue for FY2024 was {f1}.",
            "figures": [
                {
                    "key": "f1",
                    "metric": "revenue",
                    "period": "FY2024",
                    "scale": "billion",
                    "source": {"row": by_period["FY2023"]},  # the wrong row
                }
            ],
        }
    )
    ans = render(ref, tools.seen_rows)
    assert "{f1}" not in ans.prose and ans.figures[0].value in ans.prose
    from addsup.analyst.score import verdicts_of

    q = make_question("t", "EXMP", "key_figures", "FY2024", "2025-06-30")
    v = verdicts_of(svc, q, ans, parse_as_of(q.as_of))
    assert v[0].status.value == "contradicted"
    data = ref.model_dump()
    data["figures"][0]["source"] = {"row": "rnope"}
    with pytest.raises(RenderError):
        render(RefAnswer.model_validate(data), tools.seen_rows)


def test_v6_grammar_lists_offered_rows() -> None:
    g = grammar(["r0000aaaa", "r1111bbbb"])
    assert '"\\"r0000aaaa\\""' in g and "rowid ::=" in g and "root ::=" in g


# traces


def test_trace_has_gen_ai_attributes_and_renders(tmp_path: Path, svc: Service) -> None:
    r = run_arm("V4", ArmContext(model=FakeModel(), service=svc, cap=100_000), QS["demo-exmp-key"])
    names = {s["attributes"].get("gen_ai.operation.name") for s in r.trace}
    assert {"chat", "execute_tool", "invoke_agent"} <= names
    chat = next(s for s in r.trace if s["attributes"].get("gen_ai.operation.name") == "chat")
    assert chat["attributes"]["gen_ai.usage.input_tokens"] > 0
    tracer = Tracer()
    with tracer.span("x", gen_ai__operation__name="chat"):
        pass
    path = tmp_path / "t.jsonl"
    tracer.write(path)
    assert read_trace(path, tracer.trace_id)[0]["name"] == "x"
    page = render_page(r.trace)
    assert page.startswith("<!doctype html>") and "reviewer" in page


def test_prompt_hashes_cover_every_prompt() -> None:
    h = prompt_hashes()
    assert "analyst.md" in h and len(h) >= 7
    assert all(len(v) == 64 for v in h.values())


# runner and Inspect


def test_runner_writes_record_and_restarts(tmp_path: Path, svc: Service) -> None:
    from addsup.records import verify_chain
    from study.runner import run

    qs = demo_questions()[:2]
    p1 = run(svc, FakeModel(), qs, ["V0", "V1"], tmp_path, kind="study1-fake", repeat_share=0.5)
    rec = json.loads(p1.read_text())
    assert len(rec["data"]["answers"]) == 6  # 2 questions x 2 arms, one question twice
    assert rec["inputs"]["trace_sha256"]
    lines = (tmp_path / "partial" / f"{rec['data']['run_id']}.jsonl").read_text().splitlines()
    run(svc, FakeModel(), qs, ["V0", "V1"], tmp_path, kind="study1-fake", repeat_share=0.5)
    again = (tmp_path / "partial" / f"{rec['data']['run_id']}.jsonl").read_text().splitlines()
    assert again == lines  # nothing ran twice
    verify_chain(tmp_path)


def test_inspect_task_runs_offline(tmp_path: Path) -> None:
    from inspect_ai import eval as inspect_eval

    from study.tasks import study1

    logs = inspect_eval(
        study1(arm="V1"), model="addsup/fake", display="none", log_dir=str(tmp_path), limit=2
    )
    log = logs[0]
    assert log.status == "success", log.error
    assert log.results is not None
    names = {s.name for s in log.results.scores}
    assert "contradicted_share" in names
    assert any(tmp_path.iterdir())


def test_questions_yaml_roundtrip(tmp_path: Path, svc: Service) -> None:
    from study.questions import build, read_questions, write_questions

    rows = [
        {"cik": "1001", "ticker": "EXMP", "split": "dev"},
        {"cik": "1002", "ticker": "SMPL", "split": "test"},
    ]
    qs = build(svc, rows, "2025-06-30")
    templates = {q.template for q in qs}
    assert {"key_figures", "two_year", "balance_cash", "harder"} <= templates
    assert any(q.template == "restated_history" and q.company == "EXMP" for q in qs)
    path = tmp_path / "q.yaml"
    write_questions(qs, path)
    assert read_questions(path) == qs
    assert all(q.template != "harder" for q in read_questions(path, include_harder=False))
    assert {q.split for q in qs if q.company == "SMPL"} == {"test"}
