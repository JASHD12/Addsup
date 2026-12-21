"""T502, T507, T508: baselines, evaluation, conformal threshold, win rule."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from addsup.analyst.gateway import Completion, Message, Params, ToolSpec
from addsup.linker.baselines import (
    BM25Ranker,
    CrossEncoderRanker,
    EmbeddingRanker,
    LLMChooser,
    RulesRanker,
    describe,
    rank,
)
from addsup.linker.data import Item, items_from_ixbrl
from addsup.linker.evaluate import (
    Result,
    accuracy_at,
    candidate_pools,
    conformal_threshold,
    decide,
    evaluate,
    paired_difference,
)
from addsup.linker.rules import FactKey

ROOT = Path(__file__).resolve().parents[1]
ITEMS = items_from_ixbrl((ROOT / "tests/fixtures/ixbrl/sample.htm").read_text(), "a-1")
KEYS = [
    FactKey("Revenues", "FY2025", "USD"),
    FactKey("Revenues", "FY2024", "USD"),
    FactKey("EarningsPerShareDiluted", "FY2025", "USD/shares"),
    FactKey("NetIncomeLoss", "FY2025", "USD"),
]


def test_describe_a_key() -> None:
    d = describe(FactKey("EarningsPerShareDiluted", "Q3 FY2025", "USD/shares"))
    assert "Earnings Per Share Diluted" in d and "quarter 3" in d and "per share" in d


@pytest.mark.parametrize("ranker", [RulesRanker(), BM25Ranker()], ids=lambda r: r.name)
def test_simple_baselines_pick_the_metric(ranker: Any) -> None:
    top = rank(ranker, "Diluted earnings per share were $[NUM] in fiscal 2025.", KEYS)[0][0]
    assert top.tag == "EarningsPerShareDiluted"


class _Encoder:
    def encode(self, texts: Sequence[str], normalize_embeddings: bool = True) -> Any:
        vecs = np.array(
            [[("share" in t) * 1.0, ("Revenue" in t or "revenue" in t) * 1.0, 0.1] for t in texts]
        )
        return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


class _Cross:
    def predict(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        return [float("per share" in d and "share" in q) for q, d in pairs]


def test_model_baselines_with_stub_models() -> None:
    e = EmbeddingRanker("stub", "0", _model=_Encoder())
    assert rank(e, "Revenue was $[NUM] billion", KEYS)[0][0].tag == "Revenues"
    c = CrossEncoderRanker("stub", "0", _model=_Cross())
    assert rank(c, "Diluted EPS per share was $[NUM]", KEYS)[0][0].tag == (
        "EarningsPerShareDiluted"
    )


class _Picker:
    name = "picker"

    def __init__(self, answer: str) -> None:
        self.answer, self.seen = answer, ""

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        self.seen = messages[-1].content
        return Completion(message=Message(role="assistant", content=self.answer))


def test_llm_chooser() -> None:
    picker = _Picker("3")
    chooser = LLMChooser(picker, k=3)
    ranked = rank(chooser, "Revenue for fiscal 2024 was $[NUM] billion", KEYS)
    listed = [ln for ln in picker.seen.splitlines() if ln[:1].isdigit()]
    assert len(listed) == 3
    chosen = listed[2].split(". ", 1)[1]
    assert describe(ranked[0][0]) == chosen and ranked[0][1] == 1.0
    assert rank(LLMChooser(_Picker("no idea"), k=3), "x [NUM]", KEYS)[0][1] < 1.0


def test_evaluate_and_pools() -> None:
    pools = candidate_pools(ITEMS)
    assert len(pools[(9001, 2025)]) == 6
    r = evaluate(RulesRanker(), ITEMS, pools, resamples=200)
    assert r.n == 6 and r.companies == 1 and 0 <= r.low <= r.top1 <= r.high <= 1
    assert r.top5 >= r.top1 and r.p95_ms >= r.p50_ms >= 0
    assert {row["id"] for row in r.per_item} == {i.id for i in ITEMS}


def _many() -> list[Item]:
    return [replace(it, id=f"{c}-{it.id}", cik=c) for c in range(1, 31) for it in ITEMS]


def test_paired_difference_and_decision() -> None:
    items = _many()
    pools = candidate_pools(items)
    rules = evaluate(RulesRanker(), items, pools, resamples=200)
    bm25 = evaluate(BM25Ranker(), items, pools, resamples=200)
    same = paired_difference(rules, rules, items, resamples=200)
    assert same == (0.0, 0.0, 0.0)
    diff = paired_difference(rules, bm25, items, resamples=200)
    assert diff[1] <= diff[0] <= diff[2]
    win = decide(rules, bm25, (7.0, 1.0, 12.0), 90.0)
    assert win["won"] is True
    assert decide(rules, bm25, (7.0, -1.0, 12.0), 90.0)["checks"]["interval_above_zero"] is False
    assert decide(rules, bm25, (7.0, 1.0, 12.0), 151.0)["won"] is False
    assert decide(rules, bm25, (4.9, 1.0, 12.0), 90.0)["won"] is False


def test_conformal_threshold() -> None:
    margins = [float(i) for i in range(100)]
    correct = [i >= 30 for i in range(100)]  # wrong below margin 30
    t = conformal_threshold(margins, correct, alpha=0.05)
    assert 20 <= t <= 30
    stats = accuracy_at(margins, correct, t)
    assert stats["accuracy"] >= 0.9 and 0 < stats["coverage"] < 1
    assert conformal_threshold([1.0, 2.0], [False, False], 0.05) == float("inf")


def test_empty_split() -> None:
    r = evaluate(RulesRanker(), [], {})
    assert isinstance(r, Result) and r.n == 0
