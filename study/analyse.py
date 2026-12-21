"""T307: the registered analysis of Study 1.

Input: a ``study1`` record (``study/runner.py``) and, optionally, the owner's labels.
Output: one dictionary, written as an ``analysis`` record by ``scripts/analyse.py``.

- Outcome: contradicted claims as a share of checkable claims, per answer.
- Contrasts: paired by question; mean difference in points with a cluster bootstrap over
  companies (10,000 resamples, seeded); exact McNemar test on the answer-level outcome
  (the answer has at least one contradicted claim); Holm over the confirmatory family.
- Guards with every contrast: required figures stated and verified per answer, share not
  checkable, numbers per answer. An arm counts as better only if its verified required
  figures per answer are not lower than V1's by more than the registered margin.
- Smallest effect of interest: 2 points. An interval inside (-2, 2) reads as "no
  difference of 2 points or more".
- Sensitivity: a multilevel logistic model at claim level (company and question as
  random intercepts), when ``statsmodels`` is installed.
- A prediction-powered estimate of the true contradicted share per arm from the owner's
  labels and the checker's verdicts.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from addsup.stats import cluster_bootstrap, holm, mcnemar_exact

CONFIRMATORY = (("V3", "V1"), ("VS", "V1"), ("V5", "V4"), ("V6", "V1"))
EXPLORATORY = (("V1T", "V1"), ("V2", "V1"), ("V5P", "V1"), ("V5P", "V5"), ("V3", "VS"))
SESOI_POINTS = 2.0
RESAMPLES = 10_000
SEED = 20261221


@dataclass(frozen=True)
class AnswerRow:
    arm: str
    question_id: str
    company: str
    template: str
    status: str
    share: float | None  # contradicted / checkable, None if nothing checkable
    contradicted: int
    verified: int
    not_checkable: int
    stated: int
    unlisted: int
    required: int
    required_stated: int
    required_verified: int
    tokens: int
    reasons: Mapping[str, int]

    @property
    def any_contradicted(self) -> bool:
        return self.contradicted > 0


def rows_from_record(record: Mapping[str, Any], repeat: int = 0) -> list[AnswerRow]:
    out = []
    for a in record["data"]["answers"]:
        if a.get("repeat", 0) != repeat:
            continue
        s = a["score"]
        out.append(
            AnswerRow(
                arm=a["arm"],
                question_id=a["question_id"],
                company=a["company"],
                template=a.get("template", ""),
                status=s["status"],
                share=s["contradicted_share"],
                contradicted=s["contradicted"],
                verified=s["verified"],
                not_checkable=s["not_checkable"],
                stated=s["stated"],
                unlisted=s["unlisted"],
                required=s["required"],
                required_stated=s.get("required_stated", 0),
                required_verified=s["required_verified"],
                tokens=s["tokens"],
                reasons=s.get("reasons", {}),
            )
        )
    return out


def _mean(xs: Sequence[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def contrast(
    rows: Sequence[AnswerRow],
    arm: str,
    base: str,
    resamples: int = RESAMPLES,
    seed: int = SEED,
    guard_margin: float = 0.5,
) -> dict[str, Any]:
    a = {r.question_id: r for r in rows if r.arm == arm}
    b = {r.question_id: r for r in rows if r.arm == base}
    both = sorted(set(a) & set(b))
    diffs: dict[str, list[float]] = {}
    paired = 0
    for q in both:
        sa, sb = a[q].share, b[q].share
        if sa is None or sb is None:
            continue
        diffs.setdefault(a[q].company, []).append(100 * (sa - sb))
        paired += 1
    if paired:
        point, lo, hi = cluster_bootstrap(diffs, resamples=resamples, seed=seed)
    else:
        point = lo = hi = math.nan
    # answer level: b10 = arm has a contradiction, base has none; b01 the other way
    b10 = sum(a[q].any_contradicted and not b[q].any_contradicted for q in both)
    b01 = sum(b[q].any_contradicted and not a[q].any_contradicted for q in both)
    p = mcnemar_exact(b10, b01)
    guard_diff = _mean([a[q].required_verified - b[q].required_verified for q in both])

    def nc_share(rs: Iterable[AnswerRow]) -> float | None:
        rs = list(rs)
        total = sum(r.verified + r.contradicted + r.not_checkable for r in rs)
        return sum(r.not_checkable for r in rs) / total if total else None

    guards = {
        "required_verified_per_answer": {
            arm: _mean([a[q].required_verified for q in both]),
            base: _mean([b[q].required_verified for q in both]),
            "difference": guard_diff,
        },
        "required_stated_share": {
            arm: _mean([a[q].required_stated / a[q].required for q in both if a[q].required]),
            base: _mean([b[q].required_stated / b[q].required for q in both if b[q].required]),
        },
        "not_checkable_share": {arm: nc_share(a.values()), base: nc_share(b.values())},
        "numbers_per_answer": {
            arm: _mean([a[q].stated + a[q].unlisted for q in both]),
            base: _mean([b[q].stated + b[q].unlisted for q in both]),
        },
        "valid_structure": {
            arm: _mean([1.0 if a[q].status == "ok" else 0.0 for q in both]),
            base: _mean([1.0 if b[q].status == "ok" else 0.0 for q in both]),
        },
    }
    guard_ok = guard_diff is None or guard_diff >= -guard_margin
    lower = not math.isnan(hi) and hi < 0
    return {
        "contrast": f"{arm} vs {base}",
        "questions": len(both),
        "paired": paired,
        "companies": len(diffs),
        "difference_points": point,
        "interval": [lo, hi],
        "within_sesoi": (not math.isnan(lo)) and lo > -SESOI_POINTS and hi < SESOI_POINTS,
        "mcnemar": {"arm_only": b10, "base_only": b01, "p": p},
        "guards": guards,
        "guard_margin": guard_margin,
        "guard_ok": guard_ok,
        "better": lower and guard_ok,
    }


def arm_summary(rows: Sequence[AnswerRow]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for arm in sorted({r.arm for r in rows}):
        rs = [r for r in rows if r.arm == arm]
        shares = [r.share for r in rs if r.share is not None]
        contradicted = sum(r.contradicted for r in rs)
        reasons: Counter[str] = Counter()
        for r in rs:
            reasons.update(r.reasons)
        verified = sum(r.verified for r in rs)
        restated = [r for r in rs if r.template == "restated_history"]
        r_contra = sum(r.contradicted for r in restated)
        r_basis = sum(
            r.reasons.get("wrong_basis", 0) + r.reasons.get("mixed_basis", 0) for r in restated
        )
        out[arm] = {
            "answers": len(rs),
            "valid_structure": sum(r.status == "ok" for r in rs),
            "mean_share_points": 100 * statistics.fmean(shares) if shares else None,
            "claims_contradicted": contradicted,
            "claims_verified": verified,
            "value_of_other_fact_share": (
                reasons.get("value_of_other_fact", 0) / contradicted if contradicted else None
            ),
            "tokens_per_answer": statistics.fmean([r.tokens for r in rs]) if rs else None,
            "tokens_per_verified_number": (sum(r.tokens for r in rs) / verified)
            if verified
            else None,
            "restated_stratum": {
                "answers": len(restated),
                "basis_share_of_contradicted": (r_basis / r_contra) if r_contra else None,
            },
        }
    return out


def repeat_agreement(first: Sequence[AnswerRow], second: Sequence[AnswerRow]) -> dict[str, Any]:
    """Run-to-run agreement on the items run twice: same answer-level outcome."""
    a = {(r.arm, r.question_id): r for r in first}
    pairs = [(a[(r.arm, r.question_id)], r) for r in second if (r.arm, r.question_id) in a]
    same = sum(x.any_contradicted == y.any_contradicted for x, y in pairs)
    return {
        "pairs": len(pairs),
        "same_outcome": same,
        "share": same / len(pairs) if pairs else None,
    }


def ppi_mean(
    predictions_unlabelled: Sequence[float],
    predictions_labelled: Sequence[float],
    labels: Sequence[float],
    z: float = 1.959963984540054,
) -> dict[str, float]:
    """Prediction-powered estimate of a mean (Angelopoulos et al., 2023): the checker's
    mean on all claims, corrected by its mean error on the labelled claims."""
    n, big_n = len(labels), len(predictions_unlabelled)
    if n == 0 or big_n == 0 or n != len(predictions_labelled):
        raise ValueError("need labelled and unlabelled claims")
    rect = [y - f for y, f in zip(labels, predictions_labelled, strict=True)]
    est = statistics.fmean(predictions_unlabelled) + statistics.fmean(rect)
    var = (statistics.pvariance(predictions_unlabelled) / big_n) + (statistics.pvariance(rect) / n)
    half = z * math.sqrt(var)
    return {"estimate": est, "low": est - half, "high": est + half, "labelled": n, "claims": big_n}


def multilevel(claims: Sequence[Mapping[str, Any]], base: str = "V1") -> dict[str, Any]:
    """Claim-level logistic model, contradicted ~ arm with random intercepts for company and
    question (variational Bayes, statsmodels). Skipped when statsmodels is missing."""
    try:
        import pandas as pd  # type: ignore[import-untyped,unused-ignore]
        from statsmodels.genmod.bayes_mixed_glm import (  # type: ignore[import-untyped,unused-ignore]
            BinomialBayesMixedGLM,
        )
    except ImportError:
        return {"skipped": "statsmodels not installed"}
    df = pd.DataFrame(list(claims))
    if df.empty or df["arm"].nunique() < 2:
        return {"skipped": "too few claims"}
    arms = [base, *sorted(a for a in df["arm"].unique() if a != base)]
    df["arm"] = pd.Categorical(df["arm"], categories=arms)
    model = BinomialBayesMixedGLM.from_formula(
        "contradicted ~ C(arm)", {"company": "0 + C(company)", "question": "0 + C(question)"}, df
    )
    fit = model.fit_vb()
    names = list(model.exog_names)
    return {
        "base": base,
        "log_odds": {n: float(m) for n, m in zip(names, fit.fe_mean, strict=True)},
        "sd": {n: float(s) for n, s in zip(names, fit.fe_sd, strict=True)},
    }


def claims_table(record: Mapping[str, Any]) -> list[dict[str, Any]]:
    out = []
    for a in record["data"]["answers"]:
        if a.get("repeat", 0):
            continue
        for v in a.get("verdicts", []):
            if v["status"] in ("verified", "contradicted"):
                out.append(
                    {
                        "arm": a["arm"],
                        "company": a["company"],
                        "question": a["question_id"],
                        "contradicted": int(v["status"] == "contradicted"),
                    }
                )
    return out


def analyse(
    record: Mapping[str, Any],
    resamples: int = RESAMPLES,
    seed: int = SEED,
    guard_margin: float = 0.5,
    with_model: bool = True,
) -> dict[str, Any]:
    rows = rows_from_record(record)
    arms = {r.arm for r in rows}
    conf = {
        f"{a} vs {b}": contrast(rows, a, b, resamples, seed, guard_margin)
        for a, b in CONFIRMATORY
        if a in arms and b in arms
    }
    adjusted = holm({k: v["mcnemar"]["p"] for k, v in conf.items()})
    for k, v in conf.items():
        v["holm"] = adjusted[k]
    expl = {
        f"{a} vs {b}": contrast(rows, a, b, resamples, seed, guard_margin)
        for a, b in EXPLORATORY
        if a in arms and b in arms
    }
    out: dict[str, Any] = {
        "outcome": "contradicted claims as a share of checkable claims, per answer",
        "sesoi_points": SESOI_POINTS,
        "resamples": resamples,
        "seed": seed,
        "confirmatory": conf,
        "exploratory": expl,
        "arms": arm_summary(rows),
    }
    second = rows_from_record(record, repeat=1)
    if second:
        out["repeat_agreement"] = repeat_agreement(rows, second)
    if with_model:
        out["multilevel"] = multilevel(claims_table(record))
    return out
