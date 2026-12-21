"""Agreement report between the checker and the referee (T110).

Run the referee first, as its own program:

    uv run python -m referee.cli --data fsds/ --claims claims.jsonl --as-of 2025-06-01 \
        > referee.jsonl

then:

    uv run python scripts/agreement.py --claims claims.jsonl --referee referee.jsonl \
        --as-of 2025-06-01 [--snapshot data/snapshot/latest] [--record]

``--record`` writes the report under ``study/records/agreement/``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from addsup.facts.model import parse_as_of
from addsup.records import write_record
from addsup.service import Service
from study.agreement import compare, main_outcomes, outcomes, read_jsonl, render


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--claims", type=Path, required=True)
    p.add_argument("--referee", type=Path, required=True)
    p.add_argument("--as-of", required=True)
    p.add_argument("--snapshot", default=None)
    p.add_argument("--record", action="store_true")
    p.add_argument("--records", type=Path, default=Path("study/records"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    service = Service.load(args.snapshot)
    as_of = parse_as_of(args.as_of)
    claims = read_jsonl(args.claims)
    agreement = compare(main_outcomes(service, claims, as_of), outcomes(read_jsonl(args.referee)))
    if args.json:
        sys.stdout.write(json.dumps(agreement.to_dict(), indent=2) + "\n")
    else:
        sys.stdout.write(render(agreement) + "\n")
    if args.record:
        path = write_record(
            args.records,
            "agreement",
            agreement.to_dict(),
            inputs={
                "claims": str(args.claims),
                "referee": str(args.referee),
                "as_of": args.as_of,
                "snapshot": service.snapshot,
            },
        )
        sys.stdout.write(f"record: {path}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
