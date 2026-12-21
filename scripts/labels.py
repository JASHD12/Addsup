"""T109/H8: make the owner's labelling sheet from a study record, and reveal it.

    uv run python scripts/labels.py make study/records/study1/<x>.json --round 1 --n 100
    (the owner marks study/labels/round-1/sheet.csv by reading each filing)
    uv run python scripts/labels.py reveal --round 1

``reveal`` writes a ``labels`` record, which the instrument gate (T304) reads. The sheet
shows the filing's index page, never the filed value or the verdict.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

from addsup.records import read_record, write_record
from study.labels import make_sheet, reveal


def sentence_of(prose: str, written: str) -> str:
    for s in re.split(r"(?<=[.!?])\s+", prose):
        if written in s:
            return s
    return prose[:300]


def rows_from_record(record: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for a in record["data"]["answers"]:
        if a.get("repeat", 0):
            continue
        answer = (a.get("result") or {}).get("answer") or {}
        prose = answer.get("prose", "")
        for i, v in enumerate(a.get("verdicts", [])):
            if v["status"] not in ("verified", "contradicted"):
                continue
            claim = v["claim"]
            written = claim.get("value_text") or str(claim["value"])
            fact = v.get("fact") or {}
            rows.append(
                {
                    "id": f"{a['question_id']}|{a['arm']}|{i}",
                    "arm": a["arm"],
                    "company": claim["company"],
                    "metric": claim["metric"],
                    "period": claim["period"],
                    "written": f"{written} {claim.get('scale', 'one')}",
                    "sentence": sentence_of(prose, written),
                    "status": v["status"],
                    "reason": v["reason"],
                    "filing_url": fact.get("url", ""),
                }
            )
    return rows


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("record", type=Path)
    m.add_argument("--round", required=True)
    m.add_argument("--n", type=int, default=100)
    m.add_argument("--seed", type=int, default=20261221)
    r = sub.add_parser("reveal")
    r.add_argument("--round", required=True)
    for s in (m, r):
        s.add_argument("--labels-dir", type=Path, default=Path("study/labels"))
        s.add_argument("--records", type=Path, default=Path("study/records"))
    args = p.parse_args(argv)
    out_dir = args.labels_dir / f"round-{args.round}"
    if args.cmd == "make":
        rows = rows_from_record(read_record(args.record))
        digest = make_sheet(rows, out_dir, args.n, args.seed)
        print(f"sheet: {out_dir / 'sheet.csv'} (key sha256 {digest})")
        return 0
    result = reveal(out_dir)
    path = write_record(args.records, "labels", result, inputs={"round": args.round})
    print(result)
    print(f"record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
