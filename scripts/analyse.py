"""T307: run the registered analysis on a study1 record and write an ``analysis`` record.

    uv run python scripts/analyse.py study/records/study1/<stamp>-study1.json [--labels L]

``--labels``: JSON lines from the owner's labelling (``study/labels.py``), each with the
claim's arm, the checker's verdict and the owner's mark, for the prediction-powered
estimate per arm.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from addsup.records import read_record, write_record
from study.analyse import analyse, claims_table, ppi_mean


def ppi_by_arm(record: dict[str, Any], labels: list[dict[str, Any]]) -> dict[str, Any]:
    claims = claims_table(record)
    out: dict[str, Any] = {}
    for arm in sorted({c["arm"] for c in claims}):
        preds = [float(c["contradicted"]) for c in claims if c["arm"] == arm]
        lab = [x for x in labels if x.get("arm") == arm]
        if not lab or not preds:
            out[arm] = {"skipped": "no labels for this arm"}
            continue
        out[arm] = ppi_mean(
            preds,
            [float(x["checker"] == "contradicted") for x in lab],
            [float(x["owner"] == "contradicted") for x in lab],
        )
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("record", type=Path)
    p.add_argument("--labels", type=Path)
    p.add_argument("--records", type=Path, default=Path("study/records"))
    p.add_argument("--resamples", type=int, default=10_000)
    args = p.parse_args(argv)
    record = read_record(args.record)
    result = analyse(record, resamples=args.resamples)
    if args.labels:
        rows = [json.loads(x) for x in args.labels.read_text().splitlines() if x.strip()]
        result["prediction_powered"] = ppi_by_arm(record, rows)
    path = write_record(
        args.records,
        "analysis",
        result,
        inputs={"record": args.record.as_posix(), "labels": str(args.labels or "")},
    )
    for name, c in result["confirmatory"].items():
        lo, hi = c["interval"]
        print(
            f"{name}: {c['difference_points']:+.2f} points [{lo:+.2f}, {hi:+.2f}], "
            f"McNemar p {c['mcnemar']['p']:.4f}, Holm {c['holm']['p_holm']:.4f}, "
            f"guard {'ok' if c['guard_ok'] else 'FAILED'}"
        )
    print(f"record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
