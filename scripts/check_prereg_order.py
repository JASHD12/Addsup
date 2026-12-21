"""T310: each study's registration tag is older than the first record of that study.

A study's records are the record kinds listed below. If a study has records, its tag
``prereg-<study>`` must exist and its commit time must be earlier than the earliest record
(``created`` field). A study with no records passes. Runs in CI with the full history
and tags (``fetch-depth: 0``).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

STUDY_KINDS = {
    "study1": ("study1", "analysis"),
    "study2": ("linker-train", "linker-eval"),
    "study3": ("serving-bench", "serving-replay"),
}


def tag_time(tag: str, repo: Path) -> datetime | None:
    out = subprocess.run(
        ["git", "log", "-1", "--format=%cI", tag, "--"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0 or not out.stdout.strip():
        return None
    return datetime.fromisoformat(out.stdout.strip())


def first_record(records: Path, kinds: tuple[str, ...]) -> tuple[datetime, str] | None:
    found: list[tuple[datetime, str]] = []
    for kind in kinds:
        for p in sorted((records / kind).glob("*.json")):
            created = json.loads(p.read_text())["created"]
            found.append((datetime.fromisoformat(created), p.as_posix()))
    return min(found) if found else None


def check(repo: Path, records: Path) -> list[str]:
    problems = []
    for study, kinds in STUDY_KINDS.items():
        first = first_record(records, kinds)
        if first is None:
            continue
        tag = f"prereg-{study}"
        t = tag_time(tag, repo)
        if t is None:
            problems.append(f"{study}: records exist ({first[1]}) but tag {tag} does not")
        elif t >= first[0]:
            problems.append(f"{study}: tag {tag} ({t}) is not older than {first[1]} ({first[0]})")
    return problems


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--repo", type=Path, default=Path("."))
    p.add_argument("--records", type=Path, default=Path("study/records"))
    args = p.parse_args(argv)
    problems = check(args.repo, args.records)
    for line in problems:
        print(line, file=sys.stderr)
    if not problems:
        print("registration order: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
