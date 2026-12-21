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


def fill(report: str, block: str, name: str = "results") -> str:
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    if start not in report or end not in report:
        raise ValueError(f"the report has no {name} markers")
    head, rest = report.split(start, 1)
    _, tail = rest.split(end, 1)
    if not block.startswith(start):
        block = f"{start}\n{block}\n{end}"
    return head + block + tail


def refusal_block(record: dict[str, Any], source: str) -> str:
    """T401: the refusal table from its record."""
    from study.refusal import markdown

    return markdown(record["data"]["table"], source)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("analysis", type=Path, nargs="?")
    p.add_argument("--refusal", type=Path, help="a refusal record (T401)")
    p.add_argument("--report", type=Path, default=Path("docs/REPORT.md"))
    args = p.parse_args(argv)
    text = args.report.read_text()
    if args.analysis:
        text = fill(text, results_block(read_record(args.analysis), args.analysis.as_posix()))
    if args.refusal:
        block = refusal_block(read_record(args.refusal), args.refusal.as_posix())
        text = fill(text, block, "refusal")
    args.report.write_text(text)
    print(f"filled {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
