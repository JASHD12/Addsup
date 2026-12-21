"""T109: the labelling sheet for the owner (H8). The checker's verdict stays hidden until
every row is marked.

``make_sheet`` writes ``study/labels/<round>/sheet.csv`` (what the owner sees: the sentence,
the claim and the filing's index link; no verdict and no filed value) and a sealed key
``.key.json`` whose SHA-256 is printed in the sheet's first line, so the key cannot change
after the sheet is made. ``reveal`` joins labels and key only when no row is blank, and
returns the precision of ``contradicted`` with a Wilson interval (the gate of T304).
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
from pathlib import Path
from typing import Any

from addsup.stats import wilson

LABELS = ("right", "wrong", "unclear")


def make_sheet(
    rows: list[dict[str, Any]], out_dir: Path, n: int, seed: int, contradicted_share: float = 0.5
) -> str:
    """rows: dicts with id, sentence, company, metric, period, written, status, filing_url.
    Draws n rows, oversampling contradicted verdicts to ``contradicted_share``."""
    rng = random.Random(seed)
    contra = [r for r in rows if r["status"] == "contradicted"]
    other = [r for r in rows if r["status"] != "contradicted"]
    k = min(len(contra), round(n * contradicted_share))
    pick = rng.sample(contra, k) + rng.sample(other, min(len(other), n - k))
    rng.shuffle(pick)
    out_dir.mkdir(parents=True, exist_ok=True)
    key = {r["id"]: {"status": r["status"], "reason": r.get("reason")} for r in pick}
    raw = json.dumps(key, sort_keys=True).encode()
    digest = hashlib.sha256(raw).hexdigest()
    (out_dir / ".key.json").write_bytes(raw)
    with (out_dir / "sheet.csv").open("w", newline="") as fh:
        fh.write(
            f"# key sha256 {digest}. Mark label as right, wrong or unclear by reading "
            "the filing; do not open .key.json.\n"
        )
        w = csv.writer(fh)
        w.writerow(
            [
                "id",
                "company",
                "metric",
                "period",
                "written",
                "sentence",
                "filing_url",
                "label",
                "note",
            ]
        )
        for r in pick:
            w.writerow(
                [
                    r["id"],
                    r["company"],
                    r["metric"],
                    r["period"],
                    r["written"],
                    r["sentence"],
                    r.get("filing_url", ""),
                    "",
                    "",
                ]
            )
    return digest


def reveal(out_dir: Path) -> dict[str, Any]:
    lines = (out_dir / "sheet.csv").read_text().splitlines()
    digest = lines[0].split()[3].rstrip(".")
    raw = (out_dir / ".key.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("the key does not match the sheet")
    key = json.loads(raw)
    rows = list(csv.DictReader(lines[1:]))
    blank = [r["id"] for r in rows if r["label"].strip() not in LABELS]
    if blank:
        raise ValueError(f"{len(blank)} rows are not marked yet")
    contra = [
        r for r in rows if key[r["id"]]["status"] == "contradicted" and r["label"] != "unclear"
    ]
    right = sum(1 for r in contra if r["label"] == "wrong")  # the checker was right
    lo, hi = wilson(right, len(contra))
    return {
        "rows": len(rows),
        "contradicted_labelled": len(contra),
        "contradicted_correct": right,
        "precision": right / len(contra) if contra else None,
        "low": lo,
        "high": hi,
        "gate_90": lo >= 0.9 if contra else False,
    }
