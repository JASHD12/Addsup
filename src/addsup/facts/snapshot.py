"""A frozen snapshot of SEC files on disk, verified against its SHA-256 manifest.

Layout written by ``scripts/snapshot.py``::

    <root>/MANIFEST.json
    <root>/company_tickers.json
    <root>/companyfacts/CIK0000320193.json
    <root>/submissions/CIK0000320193.json          (+ CIK..-submissions-001.json pages)
    <root>/headers/<accession>.txt                  (optional: filing headers)

The manifest lists every file with its size and SHA-256, the time the snapshot was taken
and where each file came from. Loading refuses a snapshot whose files do not match.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from addsup.facts.model import FactRow, Filing
from addsup.facts.sec import (
    FactStore,
    filings_from_submissions,
    parse_header_acceptance,
    rows_from_companyfacts,
)

MANIFEST = "MANIFEST.json"


@dataclass(frozen=True)
class Company:
    cik: int
    ticker: str
    name: str


class CompanyIndex:
    """Resolve a ticker, a CIK or a name to a company."""

    def __init__(self, companies: Iterable[Company]):
        self._by_cik: dict[int, Company] = {}
        self._by_ticker: dict[str, Company] = {}
        for c in companies:
            self._by_cik.setdefault(c.cik, c)
            self._by_ticker.setdefault(c.ticker.upper(), c)

    def __iter__(self) -> Iterator[Company]:
        return iter(self._by_cik.values())

    def __len__(self) -> int:
        return len(self._by_cik)

    def resolve(self, query: str | int) -> Company | None:
        if isinstance(query, int):
            return self._by_cik.get(query)
        q = query.strip()
        if q.upper().startswith("CIK"):
            q = q[3:]
        if q.isdigit():
            return self._by_cik.get(int(q))
        hit = self._by_ticker.get(q.upper().replace(".", "-"))
        if hit is not None:
            return hit
        low = q.lower()
        matches = [c for c in self._by_cik.values() if low in c.name.lower()]
        return matches[0] if len(matches) == 1 else None

    def search(self, query: str, limit: int = 10) -> list[Company]:
        low = query.strip().lower()
        exact = self.resolve(query)
        out = [exact] if exact else []
        for c in self._by_cik.values():
            if c not in out and (low in c.name.lower() or low == c.ticker.lower()):
                out.append(c)
            if len(out) >= limit:
                break
        return out

    @classmethod
    def from_sec_tickers(cls, data: dict[str, Any]) -> CompanyIndex:
        """Parse the SEC's ``company_tickers.json`` ({"0": {"cik_str", "ticker", "title"}})."""
        return cls(
            Company(cik=int(v["cik_str"]), ticker=str(v["ticker"]), name=str(v["title"]))
            for v in data.values()
        )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(root: Path, taken_at: datetime, sources: dict[str, str]) -> dict[str, Any]:
    files = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name != MANIFEST:
            rel = p.relative_to(root).as_posix()
            files[rel] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}
    manifest = {
        "format": 1,
        "taken_at": taken_at.isoformat(),
        "sources": sources,
        "files": files,
    }
    (root / MANIFEST).write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


class ManifestError(RuntimeError):
    pass


def verify_manifest(root: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((root / MANIFEST).read_text())
    for rel, meta in manifest["files"].items():
        p = root / rel
        if not p.is_file():
            raise ManifestError(f"missing file: {rel}")
        if sha256_file(p) != meta["sha256"]:
            raise ManifestError(f"hash mismatch: {rel}")
    return manifest


def cik_file(cik: int) -> str:
    return f"CIK{cik:010d}.json"


class Snapshot:
    def __init__(self, root: Path | str, verify: bool = True):
        self.root = Path(root)
        self.manifest = verify_manifest(self.root) if verify else {}

    @property
    def taken_at(self) -> str | None:
        return self.manifest.get("taken_at")

    def companies(self) -> CompanyIndex:
        tickers = self.root / "company_tickers.json"
        index = CompanyIndex.from_sec_tickers(json.loads(tickers.read_text()))
        present = {int(p.stem[3:]) for p in (self.root / "companyfacts").glob("CIK*.json")}
        return CompanyIndex(c for c in index if c.cik in present)

    def ciks(self) -> list[int]:
        return sorted(int(p.stem[3:]) for p in (self.root / "companyfacts").glob("CIK*.json"))

    def filings(self, cik: int) -> dict[str, Filing]:
        sub_dir = self.root / "submissions"
        main = sub_dir / cik_file(cik)
        if not main.is_file():
            return {}
        sub = json.loads(main.read_text())
        pages = [
            json.loads(p.read_text())
            for p in sorted(sub_dir.glob(f"CIK{cik:010d}-submissions-*.json"))
        ]
        filings = filings_from_submissions(sub, pages)
        headers = self.root / "headers"
        if headers.is_dir():
            for accn, f in list(filings.items()):
                h = headers / f"{accn}.txt"
                if h.is_file():
                    accepted = parse_header_acceptance(h.read_text(errors="replace"))
                    if accepted is not None:
                        filings[accn] = f.model_copy(
                            update={"accepted": accepted, "accepted_source": "sgml_header"}
                        )
        return filings

    def rows(self, cik: int) -> list[FactRow]:
        cf = json.loads((self.root / "companyfacts" / cik_file(cik)).read_text())
        return list(rows_from_companyfacts(cf, self.filings(cik)))

    def store(self, ciks: Iterable[int] | None = None) -> FactStore:
        store = FactStore()
        index = {c.cik: c.name for c in self.companies()}
        for cik in ciks if ciks is not None else self.ciks():
            store.add(self.rows(cik))
            if cik in index:
                store.names[cik] = index[cik]
        return store
