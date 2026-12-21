"""T503 to T505, T508: training examples, hard negatives, shape tokens, tie-breaker."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from addsup.linker.data import Item, items_from_ixbrl
from addsup.linker.model import TieBreaker, variant_texts
from addsup.linker.rules import MASK, FactKey
from addsup.linker.train import (
    KINDS,
    Index,
    TrainConfig,
    candidate_text,
    cross_pairs,
    examples,
    grid,
    hard_negatives,
    mlm_corpus,
    number_shape,
    shape_tokens,
    version_of,
)
from addsup.service import Service

ROOT = Path(__file__).resolve().parents[1]
ITEMS = items_from_ixbrl((ROOT / "tests/fixtures/ixbrl/sample.htm").read_text(), "a-1")


def _world() -> list[Item]:
    later = [
        replace(
            it,
            id=f"L{it.id}",
            accn="a-2",
            fy=2026,
            period=it.period.replace("2025", "2026").replace("2024", "2025"),
        )
        for it in ITEMS
    ]
    other = [replace(it, id=f"O{it.id}", cik=9002, accn="b-1") for it in ITEMS]
    same_value = replace(ITEMS[3], id="sv", tag="NetIncomeLoss", unit="USD/shares")
    return ITEMS + later + other + [same_value]


def test_seven_kinds_of_hard_negatives() -> None:
    world = _world()
    ix = Index.build(world)
    names = {9001: "Example Holdings Inc", 9002: "Example Holding Corp"}
    eps = ITEMS[3]
    assert eps.tag == "EarningsPerShareDiluted"
    negs = hard_negatives(eps, ix, names)
    kinds = {n.kind for n in negs}
    assert kinds >= {"same_value", "basis", "scale", "similar_company", "later_filing"}
    revenue_fy = ITEMS[0]
    kinds_rev = {n.kind for n in hard_negatives(revenue_fy, ix, names)}
    assert {"wrong_year", "quarter_year"} <= kinds_rev
    assert set(KINDS) == kinds | kinds_rev
    positive = candidate_text(eps.key(), eps.scale, version_of(eps))
    assert all(n.text != positive for n in negs)
    assert any("Example Holding Corp" in n.text for n in negs)


def test_no_negative_leaks_beyond_its_kind() -> None:
    ix = Index.build(_world())
    for n in hard_negatives(ITEMS[1], ix):  # the FY2024 comparative in the FY2025 report
        if n.kind != "later_filing":
            assert "2026" not in n.text


def test_versions() -> None:
    assert version_of(ITEMS[0]) == "first" and version_of(ITEMS[1]) == "later"


def test_number_shape() -> None:
    t = "Revenue rose 12.5% to $1,234.5 million from $[NUM] million in 2024."
    s = number_shape(t)
    assert MASK in s and "[N:dd.d]" in s and "[N:d,ddd.d]" in s and "[N:dddd]" in s
    assert shape_tokens([s]) == ["[N:d,ddd.d]", "[N:dd.d]", "[N:dddd]"]


def test_examples_and_pairs() -> None:
    world = _world()
    exs = list(examples(ITEMS, Index.build(world), shapes=True))
    assert len(exs) == len(ITEMS)
    assert all(e.negatives for e in exs) and all(MASK in e.anchor for e in exs)
    pairs, labels = cross_pairs(exs)
    assert labels.count(1.0) == len(exs) and len(pairs) == len(labels)
    corpus = list(mlm_corpus(ITEMS))
    assert all(MASK not in c for c in corpus) and "130.5" in corpus[0]


def test_registered_grid() -> None:
    g = grid("jhu-clsp/ettin-encoder-68m", "rev", "out")
    assert len(g) == 12 and len({c.out for c in g}) == 12
    assert {(c.shapes, c.continued_pretraining) for c in g} == {
        (False, False),
        (True, False),
        (False, True),
        (True, True),
    }
    assert TrainConfig("x/y", "r", "o", from_scratch=True).name() == "y-s0-scratch"


def test_variants_cover_scale_and_version() -> None:
    v = variant_texts(FactKey("Revenues", "FY2025", "USD"))
    assert len(v) == 12 and any("in millions" in t and "as restated" in t for t in v)


class _Oracle:
    """A ranker that knows the answer: revenue FY2024 of the demo company."""

    name = "oracle"

    def __init__(self, margin: float) -> None:
        self.margin = margin

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]:
        return [self.margin if (k.tag, k.period) == ("Revenues", "FY2024") else 0.0 for k in keys]


@pytest.fixture(scope="module")
def svc() -> Service:
    return Service.load("demo")


def test_tiebreaker_binds_only_above_threshold(svc: Service) -> None:
    text = "The figure we keep coming back to is $27.2 billion."
    plain = svc.verify_text(text, company="EXMP")
    assert plain.summary.claims == 0 and plain.summary.unbound == 1
    low = svc.verify_text(text, company="EXMP", tiebreak=TieBreaker(_Oracle(0.5), 1.0))
    assert low.summary.claims == 0
    tb = TieBreaker(_Oracle(5.0), 1.0)
    linked = svc.verify_text(text, company="EXMP", tiebreak=tb)
    assert linked.summary.claims == 1 and linked.summary.unbound == 0
    v = linked.verdicts[0]
    assert v.note and "linker model" in v.note
    assert v.claim.metric == "revenue" and v.claim.period == "FY2024"
    assert tb.linked == ["$27.2 billion"]


def test_run_script_evaluates_and_decides(tmp_path: Path) -> None:
    import importlib.util

    from addsup.linker.data import write_jsonl

    world = [replace(it, id=f"{c}-{it.id}", cik=c) for c in range(1, 25) for it in ITEMS]
    data = tmp_path / "data"
    write_jsonl(world[:60], data / "train.jsonl")
    write_jsonl(world[60:100], data / "test_years.jsonl")
    write_jsonl(world[100:], data / "test_companies.jsonl")
    spec = importlib.util.spec_from_file_location("linker_run", ROOT / "scripts/linker_run.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rec = tmp_path / "rec"
    assert (
        mod.main(
            [
                "evaluate",
                "--data",
                str(data),
                "--ranker",
                "rules",
                "--ranker",
                "bm25",
                "--records",
                str(rec),
            ]
        )
        == 0
    )
    ev = next((rec / "linker-eval").glob("*.json"))
    from addsup.records import read_record, write_record

    data_ev = read_record(ev)["data"]
    assert set(data_ev["results"]) == {"rules", "bm25"}
    # A trained model's results, as the GPU run would add them:
    data_ev["results"]["linker:x"] = data_ev["results"]["rules"]
    data_ev.update(best_model="linker:x", best_baseline="bm25", difference=[6.0, 1.0, 9.0])
    ev2 = write_record(rec, "linker-eval", data_ev)
    lat = write_record(rec, "linker-latency", {"p95_ms": 120.0, "p50_ms": 80.0, "n": 10})
    assert (
        mod.main(["decide", "--eval", str(ev2), "--latency", str(lat), "--records", str(rec)]) == 0
    )
    decision = read_record(next((rec / "linker-decision").glob("*.json")))["data"]
    assert decision["won"] is True and decision["model"] == "linker:x"
    with pytest.raises(SystemExit):
        mod.make_ranker("embedding:some/model")  # no pinned revision
