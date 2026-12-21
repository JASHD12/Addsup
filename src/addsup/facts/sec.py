"""Read SEC company-facts and submissions files into fact rows; the as-of query.

`facts(cik, tags, as_of)` is the only way the rest of the code reads facts, so the as-of
rule (rule 3) is enforced here once: no returned row was accepted after the as-of time.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from addsup.facts.model import FactRow, Filing, ensure_utc, impute_acceptance


def parse_acceptance(text: str | None) -> datetime | None:
    """Parse an acceptance time as the submissions file writes it.

    The submissions file writes times such as ``2024-02-21T16:32:16.000Z``. `edgar-pit` found
    these unreliable, so they are only used through :func:`impute_acceptance`. A header time
    (``<ACCEPTANCE-DATETIME>20240221163216``, New York time) overrides both when the snapshot
    holds the filing's header; see :func:`parse_header_acceptance`.
    """
    if not text:
        return None
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def parse_header_acceptance(text: str) -> datetime | None:
    """Parse ``<ACCEPTANCE-DATETIME>`` from a filing header (local New York time).

    An ambiguous local time at the end of daylight saving resolves to the later instant.
    """
    from addsup.facts.model import EASTERN

    for line in text.splitlines():
        if "ACCEPTANCE-DATETIME" in line:
            tail = line.split("ACCEPTANCE-DATETIME", 1)[1]
            digits = "".join(ch for ch in tail if ch.isdigit())
            if len(digits) >= 14:
                naive = datetime.strptime(digits[:14], "%Y%m%d%H%M%S")
                local = naive.replace(tzinfo=EASTERN, fold=1)
                return local.astimezone(UTC)
    return None


def filings_from_submissions(
    sub: Mapping[str, Any], extra_pages: Iterable[Mapping[str, Any]] = ()
) -> dict[str, Filing]:
    """Map accession number to filing metadata from a submissions file and its extra pages."""
    cik = int(sub["cik"])
    out: dict[str, Filing] = {}
    pages: list[Mapping[str, Any]] = [sub.get("filings", {}).get("recent", {}), *extra_pages]
    for page in pages:
        accns = page.get("accessionNumber", [])
        for i, accn in enumerate(accns):
            report = page.get("reportDate", [None] * len(accns))[i]
            filed = date.fromisoformat(page["filingDate"][i])
            api = parse_acceptance(page.get("acceptanceDateTime", [None] * len(accns))[i])
            out[accn] = Filing(
                cik=cik,
                accn=accn,
                form=page.get("form", [""] * len(accns))[i],
                filed=filed,
                accepted=impute_acceptance(filed, api),
                accepted_api=api,
                accepted_source="imputed",
                report_date=date.fromisoformat(report) if report else None,
            )
    return out


def rows_from_companyfacts(
    cf: Mapping[str, Any], filings: Mapping[str, Filing] | None = None
) -> Iterator[FactRow]:
    """Yield one row per (tag, unit, filed value) from a company-facts file."""
    cik = int(cf["cik"])
    filings = filings or {}
    for taxonomy, tags in cf.get("facts", {}).items():
        for tag, body in tags.items():
            for unit, values in body.get("units", {}).items():
                for v in values:
                    filing = filings.get(v["accn"])
                    yield FactRow(
                        cik=cik,
                        taxonomy=taxonomy,
                        tag=tag,
                        unit=unit,
                        start=date.fromisoformat(v["start"]) if v.get("start") else None,
                        end=date.fromisoformat(v["end"]),
                        val=Decimal(str(v["val"])),
                        accn=v["accn"],
                        fy=v.get("fy"),
                        fp=v.get("fp"),
                        form=v.get("form", ""),
                        filed=date.fromisoformat(v["filed"]),
                        frame=v.get("frame"),
                        accepted=filing.accepted if filing else None,
                        accepted_source=filing.accepted_source if filing else None,
                    )


class FactStore:
    """In-memory store of fact rows for many companies, queried as of a time."""

    def __init__(self, rows: Iterable[FactRow] = (), names: Mapping[int, str] | None = None):
        self._rows: dict[int, list[FactRow]] = {}
        self.names: dict[int, str] = dict(names or {})
        for row in rows:
            self._rows.setdefault(row.cik, []).append(row)

    def add(self, rows: Iterable[FactRow]) -> None:
        for row in rows:
            self._rows.setdefault(row.cik, []).append(row)

    @property
    def ciks(self) -> list[int]:
        return sorted(self._rows)

    def facts(
        self, cik: int, tags: Iterable[str] | None = None, as_of: datetime | None = None
    ) -> list[FactRow]:
        """Rows of one company, optionally limited to tags, visible at ``as_of``.

        Rows are ordered by visibility time, then accession number, so that the first
        filed version comes first.
        """
        cutoff = ensure_utc(as_of) if as_of is not None else None
        wanted = set(tags) if tags is not None else None
        rows = [
            r
            for r in self._rows.get(cik, [])
            if (wanted is None or r.tag in wanted) and r.visible(cutoff)
        ]
        rows.sort(key=lambda r: (r.visible_at, r.accn))
        return rows

    def first_visible(self, cik: int) -> datetime | None:
        rows = self._rows.get(cik, [])
        return min((r.visible_at for r in rows), default=None)


def facts(
    store: FactStore, cik: int, tags: Iterable[str] | None, as_of: datetime | None
) -> list[FactRow]:
    """Module-level form of :meth:`FactStore.facts`, as named in the plan (T101)."""
    return store.facts(cik, tags, as_of)
