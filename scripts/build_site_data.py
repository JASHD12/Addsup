"""T403: write the data files the static site reads (``web/data/``).

    uv run python scripts/build_site_data.py --snapshot demo
    uv run python scripts/build_site_data.py --snapshot data/snapshot/latest \
        --first-screen study/records/restatements/<x>.json

Every file carries its source. With the demo snapshot, every file says "invented demo
companies, not real data". With a real snapshot, the first screen must come from a record
(rule 4): the T008 record that confirms the two filed values.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from addsup.analyst.arms import ArmContext, run_arm
from addsup.analyst.fake import FakeModel
from addsup.analyst.question import demo_questions
from addsup.analyst.score import score
from addsup.facts.concepts import METRICS
from addsup.facts.coverage import last_complete_year
from addsup.records import read_record
from addsup.service import Service

DEMO_NOTE = "Invented demo companies, not real data."


def first_screen_demo(service: Service) -> dict[str, Any]:
    h = service.history("EXMP", "eps_diluted", "FY2024")
    first, last = h.versions[0], h.versions[-1]
    return {
        "source": "demo snapshot",
        "note": DEMO_NOTE,
        "company": h.company,
        "label": "Diluted earnings per share, fiscal 2024",
        "values": [
            {
                "value": first.value,
                "basis": "as first reported",
                "form": first.fact.form,
                "filed": first.fact.filed,
                "url": first.fact.url,
            },
            {
                "value": last.value,
                "basis": "after the ten-for-one split",
                "form": last.fact.form,
                "filed": last.fact.filed,
                "url": last.fact.url,
            },
        ],
    }


def first_screen_from_record(path: Path) -> dict[str, Any]:
    rec = read_record(path)
    ex = rec["data"]["first_screen"]
    return {"source": path.as_posix(), "note": "", **ex}


def company_facts(service: Service, ticker: str, years: int = 3) -> dict[str, Any]:
    c = service.companies.resolve(ticker)
    assert c is not None
    last = last_complete_year(service.store, c.cik, None)
    out: dict[str, Any] = {"ticker": c.ticker, "name": c.name, "cik": c.cik, "periods": {}}
    if last is None:
        return out
    for fy in range(last - years + 1, last + 1):
        period = f"FY{fy}"
        out["periods"][period] = {
            m: service.history(c.ticker, m, period).model_dump(mode="json") for m in METRICS
        }
    return out


def recorded_answer(service: Service) -> dict[str, Any]:
    q = next(q for q in demo_questions() if q.id == "demo-exmp-two")
    ctx = ArmContext(model=FakeModel(error_rate=0.3, seed=2), service=service, cap=60_000)
    result = run_arm("V5", ctx, q)
    s, verdicts = score(service, q, result)
    return {
        "source": "dry run with the fake model",
        "note": "Fake model on invented demo companies: shows the steps, measures nothing.",
        "question": q.model_dump(),
        "result": result.to_dict(),
        "score": s.model_dump(),
        "verdicts": [v.model_dump(mode="json") for v in verdicts],
        "trace": result.trace,
    }


SERVING_LIMIT = "A T4 is a 2018 card with no bfloat16 and no FP8; these results describe this card."


def serving_page(root: Path | None) -> dict[str, Any]:
    """T607: Study 3 rows from the serving records only (rule 4). Dry-run records are
    never shown."""
    rows: list[dict[str, Any]] = []
    if root is not None:
        for path in sorted(root.glob("serving-*/*.json")):
            if "dryrun" in path.parts:
                continue
            rec = read_record(path)
            d, inp = rec["data"], rec.get("inputs", {})
            base = {
                "record": path.as_posix(),
                "kind": rec["kind"],
                "date": str(rec.get("created", ""))[:10],
                "model": inp.get("model"),
                "engine": inp.get("engine"),
                "gpu": inp.get("gpu"),
                "settings": inp.get("settings", {}),
                "price_source": inp.get("price_source", ""),
            }
            points = d.get("points") if rec["kind"] == "serving-capacity" else [d]
            for pt in points or []:
                rows.append(
                    {
                        **base,
                        "shape": inp.get("shape"),
                        "bucket": pt.get("bucket", inp.get("bucket")),
                        "concurrency": pt.get("concurrency"),
                        "ttft_s": pt.get("ttft_s"),
                        "between_tokens_s": pt.get("between_tokens_s"),
                        "tokens_per_second": pt.get("tokens_per_second"),
                        "good_per_hour": pt.get("good_per_hour"),
                        "cost_per_1000_good": pt.get("cost_per_1000_good"),
                        "contradicted_share": pt.get("contradicted_share"),
                        "invalid": pt.get("invalid"),
                        "timeouts": pt.get("timeouts"),
                    }
                )
    return {
        "note": "" if rows else "Study 3 has not run yet. Results appear here with their records.",
        "limit": SERVING_LIMIT,
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--snapshot", default="demo")
    p.add_argument("--first-screen", type=Path, help="the T008 record (real snapshots)")
    p.add_argument("--out", type=Path, default=Path("web/data"))
    p.add_argument("--companies", default="", help="tickers for offline fact pages")
    p.add_argument("--records", type=Path, default=None, help="study/records, for Study 3")
    args = p.parse_args(argv)
    demo = args.snapshot == "demo"
    if not demo and args.first_screen is None:
        p.error("a real snapshot needs --first-screen <T008 record> (rule 4)")
    service = Service.load(args.snapshot)
    out = args.out
    (out / "facts").mkdir(parents=True, exist_ok=True)

    def dump(name: str, obj: Any) -> None:
        (out / name).write_text(json.dumps(obj, indent=1, default=str) + "\n")

    first = first_screen_demo(service) if demo else first_screen_from_record(args.first_screen)
    dump("first_screen.json", first)
    tickers = [t for t in args.companies.split(",") if t] or [c.ticker for c in service.companies]
    dump(
        "companies.json",
        {
            "snapshot": service.snapshot,
            "note": DEMO_NOTE if demo else "",
            "companies": [
                {"ticker": c.ticker, "name": c.name, "cik": c.cik}
                for c in service.companies
                if c.ticker in tickers
            ],
        },
    )
    for t in tickers:
        dump(f"facts/{t}.json", company_facts(service, t))
    dump("answer.json", recorded_answer(service))
    dump("serving.json", serving_page(args.records))
    if not (out / "studies.json").exists():
        dump(
            "studies.json",
            {
                "note": "No study has been run yet. Results appear here with their records.",
                "studies": [],
            },
        )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
