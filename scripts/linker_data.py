"""T501: fetch inline XBRL reports of the training filers and build the linker data set.

    SEC_USER_AGENT=... uv run python -m scripts.linker_data fetch \
        --filers data/companies/training_filers.txt --out data/linker/docs [--per-company 6]
    uv run python -m scripts.linker_data build --docs data/linker/docs \
        --study data/companies/companies.csv --out data/linker

`fetch` needs the SEC hosts (HUMAN_TODO, H3 network) and at most five requests a second.
`build` is offline: it parses every document, drops dimensional and custom tags, splits by
company and by fiscal year, refuses study companies (rule 11) and writes JSONL with a record.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from addsup.facts.fetch import SecClient, user_agent_from_env
from addsup.linker.data import items_from_ixbrl, split, write_jsonl
from addsup.records import write_record

FORMS = ("10-K", "10-Q")


def reports_to_fetch(sub: dict[str, Any], per_company: int) -> list[tuple[str, str, str]]:
    """(accn, form, primary document) of the latest inline XBRL 10-K and 10-Q filings."""
    recent = sub.get("filings", {}).get("recent", {})
    out = []
    for i, accn in enumerate(recent.get("accessionNumber", [])):
        form = recent["form"][i]
        inline = recent.get("isInlineXBRL", [0] * (i + 1))[i]
        if form in FORMS and inline:
            out.append((accn, form, recent["primaryDocument"][i]))
        if len(out) >= per_company:
            break
    return out


def fetch(client: SecClient, ciks: list[int], out: Path, per_company: int) -> int:
    n = 0
    for cik in ciks:
        sub = client.json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
        if not sub:
            continue
        for accn, _form, doc in reports_to_fetch(sub, per_company):
            path = out / str(cik) / f"{accn}.htm"
            if path.exists():
                continue
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/{doc}"
            resp = client.get(url)
            if resp is None:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.content)
            n += 1
    return n


def study_ciks(path: Path) -> set[int]:
    with path.open() as fh:
        return {int(r["cik"]) for r in csv.DictReader(fh)}


def build(docs: Path, study: set[int], out: Path, records: Path | None) -> dict[str, Any]:
    items = []
    for f in sorted(docs.glob("*/*.htm")):
        items += items_from_ixbrl(
            f.read_text(encoding="utf-8", errors="replace"), f.stem, int(f.parent.name)
        )
    s = split(items, study)
    counts = {
        "documents": len(list(docs.glob("*/*.htm"))),
        "items": len(items),
        "train": write_jsonl(s.train, out / "train.jsonl"),
        "test_years": write_jsonl(s.test_years, out / "test_years.jsonl"),
        "test_companies": write_jsonl(s.test_companies, out / "test_companies.jsonl"),
        "companies": {
            "train": len({i.cik for i in s.train}),
            "test_companies": len({i.cik for i in s.test_companies}),
        },
        "kinds": dict(Counter(i.kind for i in items)),
        "dropped_study_items": sum(1 for i in items if i.cik in study),
    }
    if records is not None:
        write_record(records, "linker-data", counts, inputs={"docs": str(docs)})
    return counts


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--filers", type=Path, required=True)
    f.add_argument("--out", type=Path, default=Path("data/linker/docs"))
    f.add_argument("--per-company", type=int, default=6)
    b = sub.add_parser("build")
    b.add_argument("--docs", type=Path, default=Path("data/linker/docs"))
    b.add_argument("--study", type=Path, required=True, help="companies.csv of the 150")
    b.add_argument("--out", type=Path, default=Path("data/linker"))
    b.add_argument("--records", type=Path, default=None)
    args = p.parse_args(argv)
    if args.cmd == "fetch":
        ciks = [int(x) for x in args.filers.read_text().split() if x.strip()]
        client = SecClient(user_agent_from_env())
        try:
            print(json.dumps({"fetched": fetch(client, ciks, args.out, args.per_company)}))
        finally:
            client.close()
    else:
        counts = build(args.docs, study_ciks(args.study), args.out, args.records)
        json.dump(counts, sys.stdout, indent=1)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
