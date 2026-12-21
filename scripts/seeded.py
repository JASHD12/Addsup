"""T108: build the seeded set and score the checkers; writes a record.

uv run python scripts/seeded.py --snapshot data/snapshot/2026-12-22 [--judge URL]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from addsup.records import write_record
from addsup.service import Service
from study.seeded import (
    build,
    companies_of,
    crossfoot_checker,
    evaluate,
    numaudit_checker,
    our_checker,
    save,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default="demo")
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--out", type=Path, default=Path("study/seeded/seeded.jsonl"))
    ap.add_argument("--records", type=Path, default=Path("study/records"))
    args = ap.parse_args(argv)
    service = Service.load(args.snapshot)
    items = build(service, companies_of(service.companies), n=args.n)
    save(items, args.out)
    flaggers = {"addsup": our_checker(service)}
    for name, make in (("crossfoot", crossfoot_checker), ("numaudit", numaudit_checker)):
        try:
            flaggers[name] = make(service)
        except ImportError:
            print(f"{name} not installed; skipped (uv sync --group compare)")
    result = evaluate(items, flaggers)
    path = write_record(
        args.records, "seeded", result, inputs={"snapshot": service.snapshot, "n": len(items)}
    )
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
