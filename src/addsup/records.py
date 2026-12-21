"""Recorded runs: every published number comes from a record file (rule 4).

A record is a JSON file under ``study/records/`` with its inputs, the code version and its
data. Records are hash-chained in ``CHAIN.jsonl``: each line holds the record's path, its
SHA-256 and the previous line's hash, so a later edit to any record or any reordering is
detected by :func:`verify_chain`.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CHAIN = "CHAIN.jsonl"
GENESIS = "0" * 64


def _canonical(data: Any) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str).encode()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_commit(cwd: Path | None = None) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            cwd=cwd,
            check=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def _last_hash(root: Path) -> str:
    chain = root / CHAIN
    if not chain.is_file():
        return GENESIS
    lines = [ln for ln in chain.read_text().splitlines() if ln.strip()]
    return json.loads(lines[-1])["chain_hash"] if lines else GENESIS


def write_record(
    root: Path,
    kind: str,
    data: Any,
    inputs: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> Path:
    """Write one record and append it to the chain. Returns the record's path."""
    root.mkdir(parents=True, exist_ok=True)
    created = (now or datetime.now(UTC)).astimezone(UTC)
    stamp = created.strftime("%Y%m%dT%H%M%SZ")
    path = root / kind / f"{stamp}-{kind}.json"
    n = 1
    while path.exists():
        n += 1
        path = root / kind / f"{stamp}-{kind}-{n}.json"
    body = {
        "kind": kind,
        "created": created.isoformat(),
        "git_commit": git_commit(),
        "inputs": inputs or {},
        "data": data,
    }
    raw = _canonical(body)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw + b"\n")
    rec_hash = sha256_bytes(raw)
    prev = _last_hash(root)
    chain_hash = sha256_bytes(f"{prev}{rec_hash}".encode())
    line = {
        "path": path.relative_to(root).as_posix(),
        "sha256": rec_hash,
        "prev": prev,
        "chain_hash": chain_hash,
    }
    with (root / CHAIN).open("a") as fh:
        fh.write(json.dumps(line, sort_keys=True) + "\n")
    return path


def read_record(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text())
    return data


class ChainError(RuntimeError):
    pass


def verify_chain(root: Path) -> int:
    """Check every record against the chain; return the number of records."""
    chain = root / CHAIN
    if not chain.is_file():
        return 0
    prev = GENESIS
    n = 0
    for raw_line in chain.read_text().splitlines():
        if not raw_line.strip():
            continue
        line = json.loads(raw_line)
        if line["prev"] != prev:
            raise ChainError(f"broken link at {line['path']}")
        body = (root / line["path"]).read_bytes().rstrip(b"\n")
        if sha256_bytes(body) != line["sha256"]:
            raise ChainError(f"record changed: {line['path']}")
        expect = sha256_bytes(f"{prev}{line['sha256']}".encode())
        if expect != line["chain_hash"]:
            raise ChainError(f"bad chain hash at {line['path']}")
        prev = line["chain_hash"]
        n += 1
    return n
