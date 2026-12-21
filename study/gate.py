"""T304: the instrument gate before the main run of Study 1.

The gate (design, Study 1): at least 90% of ``contradicted`` verdicts are right on the
owner's labelled sample, judged by the Wilson lower bound. The seeded errors (T108), the
referee (T110) and the outside checks (T111) are reported beside it; each disagreement
of the referee is decided by reading the filing (T309). If the gate fails, the study
stops and the owner decides (rule 14).

    uv run python -m study.gate [--records study/records]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from addsup.records import read_record, write_record


def latest(records: Path, kind: str) -> tuple[str, dict[str, Any]] | None:
    """The last record of a kind in the order of the chain."""
    chain = records / "CHAIN.jsonl"
    if not chain.exists():
        return None
    last = None
    for line in chain.read_text().splitlines():
        if line.strip():
            path = json.loads(line)["path"]
            if path.startswith(f"{kind}/"):
                last = records / path
    return (last.as_posix(), read_record(last)) if last else None


def gate(records: Path) -> dict[str, Any]:
    parts: dict[str, Any] = {}
    for kind in ("labels", "seeded", "agreement", "outside_checks"):
        found = latest(records, kind)
        parts[kind] = {"record": found[0], "data": found[1]["data"]} if found else None
    labels = parts["labels"]
    if labels is None:
        verdict = {"passed": False, "why": "no labels record yet (H8)"}
    else:
        ok = bool(labels["data"].get("gate_90"))
        verdict = {
            "passed": ok,
            "why": (
                f"Wilson lower bound {labels['data'].get('low'):.3f} "
                f"{'>=' if ok else '<'} 0.90 on {labels['data'].get('contradicted_labelled')} "
                "contradicted verdicts"
            ),
        }
    agreement = parts["agreement"]
    open_disagreements = (
        sum(d.get("decision") is None for d in agreement["data"].get("disagreements", []))
        if agreement
        else None
    )
    missing = [k for k, v in parts.items() if v is None]
    return {
        **verdict,
        "missing": missing,
        "referee_disagreements_undecided": open_disagreements,
        "parts": {k: (v["record"] if v else None) for k, v in parts.items()},
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--records", type=Path, default=Path("study/records"))
    p.add_argument("--write", action="store_true", help="write a gate record")
    args = p.parse_args(argv)
    result = gate(args.records)
    print(json.dumps(result, indent=1))
    if args.write:
        print(write_record(args.records, "gate", result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
