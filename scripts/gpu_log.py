"""Append one row to docs/GPU_LOG.md from a gpu/run.py result.json (T007).

uv run python scripts/gpu_log.py out/result.json --quota "12.5 h left"
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HEADER = (
    "# GPU log\n\nOne row per free-GPU run (T007). Filled from each run's result.json by "
    "`scripts/gpu_log.py`.\n\n"
    "| Date | Task | Commit | Card | Driver | Versions | Tokens/s (1, 8 parallel) | Quota |\n"
    "|---|---|---|---|---|---|---|---|\n"
)


def row(result: dict, quota: str) -> str:  # type: ignore[type-arg]
    smi = str(result.get("nvidia_smi", "")).split(",")
    card = smi[0].strip() if smi and smi[0] else "-"
    driver = smi[1].strip() if len(smi) > 1 else "-"
    versions = f"torch {result.get('torch', '-')}, cuda {result.get('cuda', '-')}"
    if result.get("vllm"):
        versions += f", vllm {result['vllm']}"
    tps = ", ".join(str(r["tokens_per_second"]) for r in result.get("runs", [])) or "-"
    return (
        f"| {str(result.get('started', ''))[:10]} | {result.get('task')} | "
        f"{str(result.get('commit', ''))[:7]} | {card} | {driver} | {versions} | {tps} | "
        f"{quota} |\n"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("result", type=Path)
    ap.add_argument("--quota", default="-")
    ap.add_argument("--log", type=Path, default=Path("docs/GPU_LOG.md"))
    args = ap.parse_args(argv)
    if not args.log.exists():
        args.log.write_text(HEADER)
    with args.log.open("a") as fh:
        fh.write(row(json.loads(args.result.read_text()), args.quota))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
