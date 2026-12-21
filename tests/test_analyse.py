"""T307 and T303/T301: the analysis on synthetic data with a known answer."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import pytest

from study.analyse import analyse, contrast, ppi_mean, rows_from_record
from study.model_choice import (
    Candidate,
    choose,
    gpu_hours,
    hosted_cost,
    outcome_from_statuses,
    read_candidates,
)
from study.pilot import choose_cap, company_sd, floor_rule, size_rule

TRUE_RATES = {"V1": 0.10, "V3": 0.10, "VS": 0.06, "V4": 0.08, "V5": 0.02, "V6": 0.05}


def synthetic_record(companies: int = 120, claims: int = 10, seed: int = 1) -> dict[str, Any]:
    """Each answer has ``claims`` checkable claims, each contradicted with the arm's true
    rate plus a company effect. The true contrasts are the differences of the rates."""
    rng = random.Random(seed)
    answers = []
    for c in range(companies):
        effect = rng.uniform(-0.03, 0.03)
        for t in ("key_figures", "two_year"):
            qid = f"c{c}-{t}"
            for arm, p in TRUE_RATES.items():
                k = sum(rng.random() < max(0.0, p + effect) for _ in range(claims))
                answers.append(
                    {
                        "arm": arm,
                        "question_id": qid,
                        "company": f"c{c}",
                        "template": t,
                        "repeat": 0,
                        "score": {
                            "status": "ok",
                            "contradicted_share": k / claims,
                            "contradicted": k,
                            "verified": claims - k,
                            "not_checkable": 1,
                            "stated": claims + 1,
                            "unlisted": 0,
                            "required": 5,
                            "required_stated": 5,
                            "required_verified": 5 - min(5, k),
                            "tokens": 1000,
                            "reasons": {"value_mismatch": k},
                        },
                        "verdicts": [
                            {"status": "contradicted" if i < k else "verified"}
                            for i in range(claims)
                        ],
                    }
                )
    return {"data": {"answers": answers}}


@pytest.fixture(scope="module")
def result() -> dict[str, Any]:
    return analyse(synthetic_record(), resamples=1000)


def test_contrasts_recover_known_differences(result: dict[str, Any]) -> None:
    conf = result["confirmatory"]
    assert set(conf) == {"V3 vs V1", "VS vs V1", "V5 vs V4", "V6 vs V1"}
    for name, truth in [
        ("V3 vs V1", 0.0),
        ("VS vs V1", -4.0),
        ("V5 vs V4", -6.0),
        ("V6 vs V1", -5.0),
    ]:
        lo, hi = conf[name]["interval"]
        assert lo <= truth <= hi, (name, conf[name]["interval"])
    assert conf["V5 vs V4"]["holm"]["reject"]
    assert not conf["V3 vs V1"]["holm"]["reject"]
    assert conf["V3 vs V1"]["within_sesoi"]
    assert conf["V5 vs V4"]["better"]


def test_holm_adjusted_not_below_raw(result: dict[str, Any]) -> None:
    for v in result["confirmatory"].values():
        assert v["holm"]["p_holm"] >= v["mcnemar"]["p"]


def test_guard_blocks_a_better_arm_that_states_less() -> None:
    rec = synthetic_record(companies=60)
    for a in rec["data"]["answers"]:
        if a["arm"] == "V5":
            a["score"]["required_verified"] = 0  # fewer verified required figures
    rows = rows_from_record(rec)
    c = contrast(rows, "V5", "V4", resamples=300)
    assert c["interval"][1] < 0  # lower share ...
    assert not c["guard_ok"] and not c["better"]  # ... but not better


def test_multilevel_runs_and_has_the_right_sign(result: dict[str, Any]) -> None:
    m = result["multilevel"]
    assert "skipped" not in m, m
    v5 = next(v for k, v in m["log_odds"].items() if "V5" in k)
    assert v5 < 0


def test_unpaired_or_uncheckable_answers_are_dropped() -> None:
    rec = synthetic_record(companies=10)
    for a in rec["data"]["answers"]:
        if a["arm"] == "V3" and a["company"] == "c0":
            a["score"]["contradicted_share"] = None
    c = contrast(rows_from_record(rec), "V3", "V1", resamples=200)
    assert c["paired"] == c["questions"] - 2


def test_ppi_corrects_a_biased_checker() -> None:
    rng = random.Random(4)
    truth = [1.0 if rng.random() < 0.10 else 0.0 for _ in range(20_000)]
    # the checker misses a third of true contradictions and adds a few false ones
    pred = [
        (1.0 if rng.random() > 0.33 else 0.0) if y else (1.0 if rng.random() < 0.01 else 0.0)
        for y in truth
    ]
    idx = rng.sample(range(len(truth)), 600)
    out = ppi_mean(pred, [pred[i] for i in idx], [truth[i] for i in idx])
    assert out["low"] <= 0.10 <= out["high"]
    assert abs(sum(pred) / len(pred) - 0.10) > 0.02  # the naive mean is off


# T303


def test_cap_rule() -> None:
    tokens: list[int | None] = [3_000] * 90 + [5_000] * 6 + [None] * 4
    assert choose_cap(tokens)["v1_cap"] == 6_000
    assert choose_cap(tokens)["cap"] == 18_000
    assert choose_cap([None] * 10)["cap"] is None


def test_floor_rule() -> None:
    assert floor_rule(1, 100)["use_harder_set"]
    assert not floor_rule(5, 100)["use_harder_set"]


def test_size_rule() -> None:
    out = size_rule(sd_points=10.0, hours_per_company=0.2)
    assert out["companies"] == 62 and out["expected_half_width"] <= 2.5
    capped = size_rule(sd_points=20.0, hours_per_company=0.9)
    assert capped["companies"] == 66 and "note" in capped
    assert company_sd({"a": [1.0, 3.0], "b": [5.0]}) == pytest.approx(2.1213, abs=1e-3)


# T301


def test_choice_rule_takes_the_largest_that_passes() -> None:
    cands = [
        Candidate("big", "r1", "apache-2.0", 27.0, True, {}),
        Candidate("mid", "r2", "apache-2.0", 9.0, True, {}),
        Candidate("small", "r3", "mit", 4.0, False, {}),
    ]
    outcomes = {
        "big": outcome_from_statuses("big", ["ok"] * 90 + ["over_cap"] * 10),
        "mid": outcome_from_statuses("mid", ["ok"] * 96 + ["no_answer"] * 4),
        "small": outcome_from_statuses("small", ["ok"] * 100),
    }
    out = choose(cands, outcomes)
    assert out["chosen"] == "mid" and out["revision"] == "r2"
    assert [r["id"] for r in out["table"]] == ["big", "mid", "small"]


def test_candidates_file_is_valid() -> None:
    cands = read_candidates(Path("study/models.yaml"))
    assert cands and all(len(c.revision) == 40 for c in cands)
    assert {c.licence for c in cands} <= {"apache-2.0", "mit"}


def test_hours_and_cost_tables() -> None:
    h = gpu_hours({"V1": 3000, "V3": 15000}, tokens_per_second=500, answers_per_arm=400)
    assert h["per_arm_hours"]["V3"] == pytest.approx(5 * h["per_arm_hours"]["V1"])
    c = hosted_cost({"V1": 2e6}, {"V1": 1e6}, 1.0, 2.0, answers_per_arm=1, arms=["V1"])
    assert c["total"] == 4.0


def test_report_block_names_its_record(result: dict[str, Any]) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("report_script", Path("scripts/report.py"))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    block = mod.results_block({"data": result}, "study/records/analysis/x.json")
    assert "study/records/analysis/x.json" in block
    assert "| V5 vs V4 |" in block
    filled = mod.fill(Path("docs/REPORT.md").read_text(), block)
    assert "No results yet." not in filled and filled.count("results:start") == 1
