"""Take a frozen snapshot of SEC files (T004).

    SEC_USER_AGENT="AddsUp research contact@example.org" \
        uv run python scripts/snapshot.py --out data/snapshot/2026-12-22 --shortlist 400

Refuses to run without SEC_USER_AGENT. At most five requests a second. Writes
company_tickers.json, companyfacts/, submissions/, optionally headers/, and MANIFEST.json
with the SHA-256 of every file.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from addsup.facts.concepts import METRICS
from addsup.facts.fetch import (
    MissingUserAgent,
    SecClient,
    frames_shortlist,
    take_snapshot,
    user_agent_from_env,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ciks", type=Path, help="file with one CIK per line")
    ap.add_argument(
        "--shortlist", type=int, default=0, help="add the N largest filers by revenue (frames API)"
    )
    ap.add_argument("--frame", default="CY2024", help="frame for the shortlist")
    ap.add_argument(
        "--headers",
        action="store_true",
        help="also fetch filing headers of 10-K and 10-Q filings (exact acceptance)",
    )
    args = ap.parse_args(argv)
    try:
        agent = user_agent_from_env()
    except MissingUserAgent as exc:
        print(exc, file=sys.stderr)
        return 2
    client = SecClient(agent)
    ciks: list[int] = []
    if args.ciks:
        ciks += [int(x) for x in args.ciks.read_text().split() if x.strip()]
    if args.shortlist:
        ciks += frames_shortlist(client, METRICS["revenue"].tags, args.frame, args.shortlist)
    ciks = list(dict.fromkeys(ciks))
    if not ciks:
        print("no CIKs: give --ciks or --shortlist", file=sys.stderr)
        return 2
    forms = ("10-K", "10-K/A", "10-Q", "10-Q/A") if args.headers else ()
    manifest = take_snapshot(client, args.out, ciks, headers_for=forms)
    print(f"{len(manifest['files'])} files, {client.requests} requests -> {args.out}")
    client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
