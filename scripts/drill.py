"""T409: repair drills. Plant one fault, find it with the tests, repair it.

    uv run python -m scripts.drill list
    uv run python -m scripts.drill start 3     # plants drill 3 in your working tree
    uv run pytest                              # find it; repair it by hand; 45 minutes
    uv run python -m scripts.drill reset 3     # only if you give up: removes the fault

Start refuses when `src/` has uncommitted changes, so a drill never mixes with real work.
Do drills on a throwaway branch.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
DRILLS = ROOT / "docs" / "interview" / "drills"


def load() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = yaml.safe_load((DRILLS / "drills.yaml").read_text())
    return data


def get(n: int) -> dict[str, Any]:
    for d in load():
        if d["id"] == n:
            return d
    raise SystemExit(f"no drill {n}")


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    p.add_argument("action", choices=["list", "start", "reset"])
    p.add_argument("n", type=int, nargs="?")
    args = p.parse_args(argv)
    if args.action == "list":
        for d in load():
            print(f"{d['id']}. {d['name']}: {d['symptom']}")
        return 0
    if args.n is None:
        raise SystemExit("which drill?")
    d = get(args.n)
    patch = str(DRILLS / d["patch"])
    if args.action == "start":
        if _git("status", "--porcelain", "--", "src").stdout.strip():
            raise SystemExit("src/ has uncommitted changes: commit or stash them first")
        r = _git("apply", patch)
        if r.returncode:
            raise SystemExit(r.stderr)
        print(f"Drill {d['id']} planted. Symptom: {d['symptom']}\nRun the tests; 45 minutes.")
        return 0
    r = _git("apply", "-R", patch)
    if r.returncode:
        print("the fault is no longer in place as planted (repaired already?)", file=sys.stderr)
        return 1
    print(f"Drill {d['id']} removed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
