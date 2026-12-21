"""T008: count restated figures on a snapshot and write a record plus docs/RESTATEMENTS.md.

uv run python scripts/count_restatements.py --snapshot data/snapshot/2026-12-22
"""

from __future__ import annotations

import argparse
from pathlib import Path

from addsup.facts.model import parse_as_of
from addsup.facts.snapshot import Snapshot
from addsup.records import write_record
from study.restatements import count
from study.select_companies import read_companies


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--companies", type=Path, default=Path("study/companies.csv"))
    ap.add_argument("--records", type=Path, default=Path("study/records"))
    args = ap.parse_args(argv)
    snap = Snapshot(args.snapshot)
    rows = read_companies(args.companies)
    ciks = [int(r["cik"]) for r in rows]
    test = {int(r["cik"]) for r in rows if r["split"] == "test"}
    as_of = parse_as_of(snap.taken_at or "")
    result = count(snap.store(ciks), ciks, test, as_of)
    path = write_record(
        args.records,
        "restatements",
        result,
        inputs={"snapshot": args.snapshot.name, "companies": str(args.companies)},
    )
    lines = [
        "# Restated figures (T008)",
        "",
        f"Record: `{path}`. Every number below comes from it.",
        "",
        f"- Facts checked: {result['facts']}",
        f"- With more than one filed version: {result['facts_with_more_than_one_version']} "
        f"({100 * result['share_with_more_than_one_version']:.1f}%)",
        f"- By kind: {result['by_kind']}",
        f"- Verdicts that flip between first and last filed: {result['verdict_flips']}",
        f"- Test companies with a restated or split figure: "
        f"{result['test_companies_with_restated_or_split']} (confirmatory stratum: "
        f"{'yes' if result['restated_stratum_confirmatory'] else 'no'})",
        "",
        "## Examples",
        "",
        "| Company | Metric | Period | Kind | First | Last |",
        "|---|---|---|---|---|---|",
    ]
    for e in result["examples"]:
        lines.append(
            f"| {e['name']} | {e['metric']} | {e['period']} | {e['kind']} | "
            f"{e['first']} ({e['first_accn']}) | {e['last']} ({e['last_accn']}) |"
        )
    Path("docs/RESTATEMENTS.md").write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
