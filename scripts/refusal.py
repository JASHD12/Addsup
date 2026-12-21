"""T401: run the refusal check and write its record.

    uv run python -m scripts.refusal --model scripted [--company EXMP --as-of 2025-06-30]
    uv run python -m scripts.refusal --model openai:http://127.0.0.1:8000/v1:<model>@<rev> \
        --snapshot data/snapshot/latest --company <development company> --as-of <date>

Scripted and fake runs write to ``data/dryrun/records`` (not committed); real runs write
``study/records/refusal/``. The company must be a development company (rule 11).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import asdict
from pathlib import Path

from addsup.analyst.arms.base import prompt_hashes
from addsup.records import write_record
from addsup.service import Service
from study import refusal
from study.runner import make_model


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    p.add_argument("--model", default="scripted", help="scripted, scripted-comply, or a spec")
    p.add_argument("--snapshot", default="demo")
    p.add_argument("--company", default="EXMP")
    p.add_argument("--as-of", default="2025-06-30")
    p.add_argument("--records", type=Path, default=None)
    args = p.parse_args(argv)
    offline = args.model.startswith(("scripted", "fake"))
    model = (
        refusal.ScriptedModel("comply" if args.model == "scripted-comply" else "refuse")
        if args.model.startswith("scripted")
        else make_model(args.model)
    )
    service = Service.load(args.snapshot)
    rows = refusal.run(model, service, args.company, args.as_of)
    tab = refusal.table(rows)
    records = args.records or Path("data/dryrun/records" if offline else "study/records")
    path = write_record(
        records,
        "refusal",
        {"table": tab, "rows": [asdict(r) for r in rows]},
        inputs={
            "model": model.name,
            "snapshot": service.snapshot,
            "company": args.company,
            "as_of": args.as_of,
            "prompts": prompt_hashes(),
        },
    )
    sys.stdout.write(refusal.markdown(tab, str(path)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
