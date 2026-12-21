"""``python -m referee.cli --data <dir> --claims claims.jsonl --as-of 2025-06-01``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from referee.check import ALL_TAGS, Referee, Verdict, check_record, load_tickers, parse_as_of
from referee.fsds import load


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m referee.cli", description=__doc__)
    p.add_argument("--data", action="append", required=True, type=Path, help="quarter dir/zip")
    p.add_argument("--claims", required=True, type=Path, help="claims, one JSON per line")
    p.add_argument("--as-of", required=True, help="date (end of day) or ISO time, New York")
    p.add_argument("--tickers", type=Path, help='JSON {"TICKER": cik}')
    args = p.parse_args(argv)
    ref = Referee(
        load(args.data, tags=ALL_TAGS), load_tickers(args.tickers) if args.tickers else {}
    )
    as_of = parse_as_of(args.as_of)
    with args.claims.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                obj: object = json.loads(line)
            except json.JSONDecodeError:
                verdict = Verdict("", "not_checkable", "bad_claim")
            else:
                verdict = check_record(ref, obj, as_of)
            sys.stdout.write(json.dumps(verdict.to_dict()) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
