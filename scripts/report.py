"""T308: write the results section of ``docs/REPORT.md`` from an analysis record.

    uv run python scripts/report.py study/records/analysis/<stamp>-analysis.json

Every number printed names the record it comes from (rule 4). The prose around the
tables is written by hand; this script only fills the block between the markers
``<!-- results:start -->`` and ``<!-- results:end -->``. A null result is printed as it is.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from addsup.records import read_record

START, END = "<!-- results:start -->", "<!-- results:end -->"


def _f(x: float | None, digits: int = 2) -> str:
    return "n/a" if x is None else f"{x:.{digits}f}"


def results_block(analysis: dict[str, Any], source: str) -> str:
    data = analysis["data"]
    lines = [
        START,
        f"Source of every number below: `{source}` (sha256 in `study/records/CHAIN.jsonl`).",
        "",
        "### Confirmatory contrasts (Holm at 0.05)",
        "",
        "| Contrast | Difference, points | 95% interval | McNemar p | Holm p | Guard | Reading |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, c in data["confirmatory"].items():
        lo, hi = c["interval"]
        if c["holm"]["reject"] and c["better"]:
            reading = "lower share"
        elif c["within_sesoi"]:
            reading = "no difference of 2 points or more"
        else:
            reading = "inconclusive"
        lines.append(
            f"| {name} | {_f(c['difference_points'])} | [{_f(lo)}, {_f(hi)}] | "
            f"{_f(c['mcnemar']['p'], 4)} | {_f(c['holm']['p_holm'], 4)} | "
            f"{'ok' if c['guard_ok'] else 'failed'} | {reading} |"
        )
    lines += [
        "",
        "### Arms",
        "",
        "| Arm | Answers | Valid structure | Mean share, points | Tokens per answer |"
        " Share `value_of_other_fact` |",
        "|---|---|---|---|---|---|",
    ]
    for arm, a in data["arms"].items():
        lines.append(
            f"| {arm} | {a['answers']} | {a['valid_structure']} | {_f(a['mean_share_points'])} | "
            f"{_f(a['tokens_per_answer'], 0)} | {_f(a['value_of_other_fact_share'])} |"
        )
    lines += ["", "### Exploratory (labelled so)", ""]
    for name, c in data["exploratory"].items():
        lo, hi = c["interval"]
        lines.append(f"- {name}: {_f(c['difference_points'])} points [{_f(lo)}, {_f(hi)}]")
    lines.append(END)
    return "\n".join(lines)


def fill(report: str, block: str) -> str:
    if START not in report or END not in report:
        raise ValueError("the report has no results markers")
    head, rest = report.split(START, 1)
    _, tail = rest.split(END, 1)
    return head + block + tail


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("analysis", type=Path)
    p.add_argument("--report", type=Path, default=Path("docs/REPORT.md"))
    args = p.parse_args(argv)
    block = results_block(read_record(args.analysis), args.analysis.as_posix())
    args.report.write_text(fill(args.report.read_text(), block))
    print(f"filled {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
