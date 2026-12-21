"""Write study/companies.csv and study/training_filers.txt from a snapshot (T005).

uv run python scripts/select_companies.py --snapshot data/snapshot/2026-12-22
"""

from __future__ import annotations

import argparse
from pathlib import Path

from addsup.facts.model import parse_as_of
from addsup.facts.snapshot import Snapshot
from study.select_companies import SEED, select, write


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--as-of", help="default: the snapshot time")
    ap.add_argument("--out", type=Path, default=Path("study"))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)
    snap = Snapshot(args.snapshot)
    as_of = parse_as_of(args.as_of or snap.taken_at or "")
    selected, training, excluded = select(snap.store(), snap.companies(), as_of, seed=args.seed)
    write(selected, training, args.out, seed=args.seed, snapshot=args.snapshot.name)
    print(f"{len(selected)} selected, {len(training)} training filers, {len(excluded)} excluded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
