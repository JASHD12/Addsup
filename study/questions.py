"""T302: ``study/questions.yaml`` from ``study/companies.csv`` and the snapshot.

Per company (its last complete fiscal year Y as of the run's as-of time): the three main
templates for Y; the restated-history template for Y-1 when a figure of Y-1 has a
restated or split-adjusted version in the window; and the harder set (all quarters of Y,
including the fourth, which companies rarely report on its own) for the floor rule.

    uv run python -m study.questions --companies study/companies.csv \
        --snapshot data/snapshot/latest --as-of 2026-12-22 --out study/questions.yaml
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import yaml

from addsup.analyst.question import Question, make_question
from addsup.facts.concepts import METRICS
from addsup.facts.coverage import last_complete_year
from addsup.facts.model import parse_as_of
from addsup.facts.periods import PeriodSpec
from addsup.facts.versions import ChangeKind
from addsup.service import Service
from addsup.verify.resolve import Resolver

MAIN = ("key_figures", "two_year", "balance_cash")


def restated_metrics(service: Service, cik: int, fy: int, as_of: datetime | None) -> list[str]:
    """Metrics whose value for ``fy`` has a later version that is a restatement or a split
    adjustment (not a small revision), as visible at ``as_of``."""
    res = Resolver(service.store, cik, as_of)
    out = []
    for name, metric in METRICS.items():
        hist = res.history(metric, PeriodSpec(fy))
        if hist is None:
            continue
        kinds = {v.kind for v in hist.versions[1:] if not v.suspect}
        if kinds & {ChangeKind.RESTATEMENT, ChangeKind.SPLIT_ADJUSTMENT}:
            out.append(name)
    return out


def build(
    service: Service,
    companies: Iterable[dict[str, str]],
    as_of: str,
    harder: bool = True,
) -> list[Question]:
    cut = parse_as_of(as_of)
    out: list[Question] = []
    for row in companies:
        cik = int(row["cik"])
        ticker = row.get("ticker") or str(cik)
        split: Literal["dev", "test"] = "dev" if row.get("split") == "dev" else "test"
        fy = last_complete_year(service.store, cik, cut)
        if fy is None:
            continue
        period = f"FY{fy}"
        for template in MAIN:
            qid = f"{ticker}-{template}-{period}".lower()
            out.append(make_question(qid, ticker, template, period, as_of, split))  # type: ignore[arg-type]
        restated = restated_metrics(service, cik, fy - 1, cut)
        if restated:
            qid = f"{ticker}-restated_history-FY{fy - 1}".lower()
            out.append(
                make_question(
                    qid, ticker, "restated_history", f"FY{fy - 1}", as_of, split, restated
                )
            )
        if harder:
            qid = f"{ticker}-harder-{period}".lower()
            out.append(make_question(qid, ticker, "harder", period, as_of, split))
    return out


def write_questions(questions: list[Question], path: Path) -> None:
    data: dict[str, Any] = {
        "version": 1,
        "questions": [q.model_dump(exclude_none=True) for q in questions],
    }
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def read_questions(path: Path, include_harder: bool = True) -> list[Question]:
    data = yaml.safe_load(path.read_text())
    qs = [Question.model_validate(q) for q in data.get("questions", [])]
    return qs if include_harder else [q for q in qs if q.template != "harder"]


def main(argv: list[str] | None = None) -> int:
    from study.select_companies import read_companies

    p = argparse.ArgumentParser(description="Build study/questions.yaml (T302)")
    p.add_argument("--companies", type=Path, default=Path("study/companies.csv"))
    p.add_argument("--snapshot", default=None)
    p.add_argument("--as-of", required=True)
    p.add_argument("--out", type=Path, default=Path("study/questions.yaml"))
    args = p.parse_args(argv)
    service = Service.load(args.snapshot)
    qs = build(service, read_companies(args.companies), args.as_of)
    write_questions(qs, args.out)
    by = {t: sum(q.template == t for q in qs) for t in {q.template for q in qs}}
    print(f"{len(qs)} questions: {by}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
