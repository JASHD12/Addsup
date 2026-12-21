"""T406: build the folders that the Hub workflow uploads. Nothing is uploaded here.

    uv run python -m scripts.hub_bundle dataset --out dist/hub/dataset
    uv run python -m scripts.hub_bundle model --model-dir <dir> --eval <record> --out dist/hub/model

The data set takes only committed study records (`study/records/`), never dry-run records,
and checks the hash chain first. The model card's results come from one record.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import yaml

from addsup.records import read_record, verify_chain

ROOT = Path(__file__).resolve().parents[1]
DATASET_ID = "jashd12/addsup-records"


def _commit() -> str:
    out = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return out.stdout.strip() or "unknown"


def eval_entries(analysis: dict[str, Any], source: str) -> list[dict[str, Any]]:
    """The Hub's `.eval_results` format: one entry per arm, its mean contradicted share."""
    data = analysis["data"]
    out = []
    for arm, a in sorted(data.get("arms", {}).items()):
        if a.get("mean_share_points") is None:
            continue
        out.append(
            {
                "dataset": {"id": DATASET_ID, "task_id": f"study1-{arm}"},
                "value": a["mean_share_points"],
                "date": analysis.get("created"),
                "source": {"url": source, "name": "AddsUp record"},
                "notes": f"mean contradicted share of checkable claims, points; arm {arm}",
            }
        )
    return out


def dataset(records: Path, labels: Path | None, out: Path) -> list[str]:
    if "dryrun" in records.parts:
        raise SystemExit("dry-run records are never published")
    verify_chain(records)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(records, out / "records")
    if labels and labels.is_dir():
        shutil.copytree(labels, out / "labels")
    analyses = (
        sorted((records / "analysis").glob("*.json")) if (records / "analysis").is_dir() else []
    )
    if analyses:
        latest = analyses[-1]
        entries = eval_entries(read_record(latest), f"records/analysis/{latest.name}")
        (out / "eval_results").mkdir()
        (out / "eval_results" / "study1.yaml").write_text(yaml.safe_dump(entries, sort_keys=False))
    files = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())
    listing = "\n".join(f"- `{f}`" for f in files) or "- (no records yet)"
    card = (ROOT / "hub" / "dataset" / "README.md").read_text()
    card = card.replace("{commit}", _commit()).replace("{contents}", listing)
    (out / "README.md").write_text(card)
    return files


def model(model_dir: Path, eval_record: Path, out: Path) -> None:
    rec = read_record(eval_record)
    data = rec["data"]
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(model_dir, out)
    rows = "\n".join(f"- {k}: {v}" for k, v in sorted(data.get("metrics", {}).items()))
    card = (ROOT / "hub" / "model" / "README.md").read_text()
    for k, v in {
        "{base_model}": str(data.get("base_model", "")),
        "{base_revision}": str(data.get("base_revision", "")),
        "{record}": eval_record.as_posix(),
        "{results}": rows or "- (none)",
    }.items():
        card = card.replace(k, v)
    (out / "README.md").write_text(card)
    entries = [
        {
            "dataset": {"id": DATASET_ID, "task_id": f"linker-{k}"},
            "value": v,
            "source": {"url": eval_record.as_posix(), "name": "AddsUp record"},
        }
        for k, v in sorted(data.get("metrics", {}).items())
    ]
    (out / ".eval_results").mkdir(exist_ok=True)
    (out / ".eval_results" / "addsup.yaml").write_text(yaml.safe_dump(entries, sort_keys=False))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = p.add_subparsers(dest="what", required=True)
    d = sub.add_parser("dataset")
    d.add_argument("--records", type=Path, default=ROOT / "study" / "records")
    d.add_argument("--labels", type=Path, default=ROOT / "study" / "labels")
    d.add_argument("--out", type=Path, default=ROOT / "dist" / "hub" / "dataset")
    m = sub.add_parser("model")
    m.add_argument("--model-dir", type=Path, required=True)
    m.add_argument("--eval", type=Path, required=True, help="the linker evaluation record")
    m.add_argument("--out", type=Path, default=ROOT / "dist" / "hub" / "model")
    args = p.parse_args(argv)
    if args.what == "dataset":
        if not args.records.is_dir():
            raise SystemExit(f"no records at {args.records}: nothing to publish")
        files = dataset(args.records, args.labels, args.out)
        print(json.dumps({"out": str(args.out), "files": len(files)}))
    else:
        model(args.model_dir, args.eval, args.out)
        print(json.dumps({"out": str(args.out)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
