"""T111: agreement of the fact layer with edgar-pit and Filing-Evidence; writes a record.

    uv run python scripts/outside_checks.py --snapshot data/snapshot/2026-12-22 \
        --edgar-pit edgar_pit_export.csv --filing-evidence questions.jsonl
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from addsup.facts.snapshot import Snapshot
from addsup.records import write_record
from study.outside import compare_edgar_pit, compare_filing_evidence, read_edgar_pit


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--edgar-pit", type=Path)
    ap.add_argument("--filing-evidence", type=Path, help="questions as JSON lines")
    ap.add_argument("--records", type=Path, default=Path("study/records"))
    args = ap.parse_args(argv)
    snap = Snapshot(args.snapshot)
    store = snap.store()
    result: dict[str, Any] = {}
    if args.edgar_pit:
        result["edgar_pit"] = compare_edgar_pit(store, read_edgar_pit(args.edgar_pit), store.ciks)
    if args.filing_evidence:
        qs = [json.loads(x) for x in args.filing_evidence.read_text().splitlines() if x]
        result["filing_evidence"] = compare_filing_evidence(store, qs)
    print(
        write_record(
            args.records, "outside_checks", result, inputs={"snapshot": args.snapshot.name}
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
