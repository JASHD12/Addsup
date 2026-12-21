"""T405: list the licence of every installed distribution and refuse forbidden ones (rule 10).

    uv run python scripts/licences.py [--python /path/to/venv/bin/python] [--markdown]

Forbidden: AGPL and SSPL licences, non-commercial licences, and `sec-edgar-mcp` by name.
A distribution with no licence information is listed as unknown and fails with --strict.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

FORBIDDEN_NAMES = {"sec-edgar-mcp"}
FORBIDDEN = re.compile(r"\bAGPL|Affero|\bSSPL\b|Non-?Commercial|CC-BY-NC", re.I)

_PROBE = """
import json
from importlib import metadata
out = []
for d in metadata.distributions():
    m = d.metadata
    classifiers = [c.split(" :: ")[-1] for c in m.get_all("Classifier") or []
                   if c.startswith("License ::")]
    text = (m.get("License") or "").strip()
    out.append({"name": m["Name"], "version": m["Version"],
                "expression": m.get("License-Expression") or "",
                "license": text.splitlines()[0][:80] if text else "",
                "classifiers": classifiers})
print(json.dumps(out))
"""


def collect(python: str | None = None) -> list[dict[str, object]]:
    exe = python or sys.executable
    out = subprocess.run([exe, "-c", _PROBE], capture_output=True, text=True, check=True)
    data: list[dict[str, object]] = json.loads(out.stdout)
    return data


def licence_of(d: dict[str, object]) -> str:
    classifiers = d.get("classifiers") or []
    assert isinstance(classifiers, list)
    return str(d.get("expression") or d.get("license") or "; ".join(classifiers) or "unknown")


def problems(dists: list[dict[str, object]], strict: bool = False) -> list[str]:
    out = []
    for d in dists:
        name = str(d["name"]).lower()
        lic = licence_of(d)
        if name in FORBIDDEN_NAMES:
            out.append(f"{name}: forbidden by name (rule 10)")
        elif FORBIDDEN.search(lic):
            out.append(f"{name}: {lic}")
        elif strict and lic == "unknown":
            out.append(f"{name}: no licence information")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    p.add_argument("--python", help="interpreter of the environment to inspect")
    p.add_argument("--markdown", action="store_true")
    p.add_argument("--strict", action="store_true")
    args = p.parse_args(argv)
    dists = sorted(collect(args.python), key=lambda d: str(d["name"]).lower())
    if args.markdown:
        print("| Package | Version | Licence |\n|---|---|---|")
        for d in dists:
            print(f"| {d['name']} | {d['version']} | {licence_of(d)} |")
    bad = problems(dists, args.strict)
    for b in bad:
        print(f"forbidden licence: {b}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
