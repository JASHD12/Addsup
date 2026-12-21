"""Polite download of SEC files for a snapshot (T004).

At most five requests a second (the SEC allows ten), a declared User-Agent from the
environment variable ``SEC_USER_AGENT`` (rule 9: no contact details in the repository),
retries with backoff on 429 and 5xx, and nothing else.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from addsup.facts.snapshot import cik_file, write_manifest

DATA = "https://data.sec.gov"
WWW = "https://www.sec.gov"
MAX_RATE = 5.0


class MissingUserAgent(RuntimeError):
    pass


def user_agent_from_env(env: dict[str, str] | None = None) -> str:
    value = (env if env is not None else dict(os.environ)).get("SEC_USER_AGENT", "").strip()
    if not value or "@" not in value:
        raise MissingUserAgent(
            "Set SEC_USER_AGENT to a name and contact address, e.g. "
            "'AddsUp research contact@example.org'. The SEC refuses anonymous automated access."
        )
    return value


@dataclass
class RateLimiter:
    rate: float = MAX_RATE
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    _next: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def wait(self) -> None:
        with self._lock:
            now = self.clock()
            if now < self._next:
                self.sleep(self._next - now)
                now = self._next
            self._next = now + 1.0 / self.rate


@dataclass
class SecClient:
    user_agent: str
    transport: httpx.BaseTransport | None = None
    limiter: RateLimiter = field(default_factory=RateLimiter)
    retries: int = 4
    sleep: Callable[[float], None] = time.sleep
    requests: int = 0

    def __post_init__(self) -> None:
        self._http = httpx.Client(
            headers={"User-Agent": self.user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=60.0,
            transport=self.transport,
            follow_redirects=True,
        )

    def get(self, url: str) -> httpx.Response | None:
        """GET with rate limit and retries; None on 404."""
        for attempt in range(self.retries + 1):
            self.limiter.wait()
            self.requests += 1
            resp = self._http.get(url)
            if resp.status_code == 404:
                return None
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.retries:
                self.sleep(min(60.0, 2.0 ** (attempt + 1)))
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError(f"gave up on {url}")

    def json(self, url: str) -> Any | None:
        resp = self.get(url)
        return None if resp is None else resp.json()

    def close(self) -> None:
        self._http.close()


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")))


def frames_shortlist(client: SecClient, tags: Iterable[str], frame: str, top: int) -> list[int]:
    """CIKs with the largest values in one frame (e.g. revenue tags, CY2024)."""
    best: dict[int, float] = {}
    for tag in tags:
        data = client.json(f"{DATA}/api/xbrl/frames/us-gaap/{tag}/USD/{frame}.json")
        for row in (data or {}).get("data", []):
            cik = int(row["cik"])
            best[cik] = max(best.get(cik, 0.0), float(row["val"]))
    return [c for c, _ in sorted(best.items(), key=lambda kv: -kv[1])[:top]]


def take_snapshot(
    client: SecClient,
    root: Path,
    ciks: Iterable[int],
    headers_for: tuple[str, ...] = (),
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Download tickers, company facts and submissions (and optionally filing headers for
    the given forms) for each CIK, then write MANIFEST.json."""
    root.mkdir(parents=True, exist_ok=True)
    sources: dict[str, str] = {}
    tickers = client.json(f"{WWW}/files/company_tickers.json")
    _write_json(root / "company_tickers.json", tickers or {})
    sources["company_tickers.json"] = f"{WWW}/files/company_tickers.json"
    for cik in ciks:
        name = cik_file(cik)
        url = f"{DATA}/api/xbrl/companyfacts/{name}"
        facts = client.json(url)
        if facts is None:
            log(f"no company facts for CIK {cik}")
            continue
        _write_json(root / "companyfacts" / name, facts)
        sources[f"companyfacts/{name}"] = url
        url = f"{DATA}/submissions/{name}"
        sub = client.json(url)
        if sub is None:
            continue
        _write_json(root / "submissions" / name, sub)
        sources[f"submissions/{name}"] = url
        for page in sub.get("filings", {}).get("files", []):
            page_url = f"{DATA}/submissions/{page['name']}"
            data = client.json(page_url)
            if data is not None:
                _write_json(root / "submissions" / page["name"], data)
                sources[f"submissions/{page['name']}"] = page_url
        if headers_for:
            recent = sub.get("filings", {}).get("recent", {})
            for accn, form in zip(
                recent.get("accessionNumber", []), recent.get("form", []), strict=False
            ):
                if form not in headers_for:
                    continue
                nodash = accn.replace("-", "")
                h_url = f"{WWW}/Archives/edgar/data/{cik}/{nodash}/{accn}-index-headers.html"
                resp = client.get(h_url)
                if resp is not None:
                    path = root / "headers" / f"{accn}.txt"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(resp.text)
                    sources[f"headers/{accn}.txt"] = h_url
        log(f"CIK {cik}: done ({client.requests} requests so far)")
    return write_manifest(root, now(), sources)
