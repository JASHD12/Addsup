"""One entry point for the CLI, the HTTP API and the MCP server: load facts once, then
resolve companies, read facts and their history, and check claims or text."""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from addsup.facts.concepts import METRICS
from addsup.facts.periods import parse_period
from addsup.facts.sec import FactStore
from addsup.facts.snapshot import Company, CompanyIndex, Snapshot
from addsup.facts.versions import Basis
from addsup.verify.claims import BasisRequest, Claim, FactRef
from addsup.verify.extract import JsonModel, from_figures, from_text, from_text_rules
from addsup.verify.match import Checker
from addsup.verify.report import Report, build_report
from addsup.verify.resolve import Resolver, fact_ref

if TYPE_CHECKING:
    from addsup.linker.model import TieBreaker

DEFAULT_SNAPSHOT = Path("data/snapshot/latest")


class FactVersion(BaseModel):
    value: str
    kind: str
    basis: str
    suspect: bool
    fact: FactRef
    also_filed_in: list[str]


class FactHistory(BaseModel):
    company: str
    cik: int
    metric: str
    period: str
    tag: str | None
    unit: str | None
    as_of: str | None
    versions: list[FactVersion]
    message: str | None = None


@dataclass
class Service:
    store: FactStore
    companies: CompanyIndex
    snapshot: str

    @classmethod
    def load(cls, snapshot: str | None = None) -> Service:
        """``demo`` for the invented demo companies; otherwise a snapshot directory
        (default: $ADDSUP_SNAPSHOT, then data/snapshot/latest)."""
        name = snapshot or os.environ.get("ADDSUP_SNAPSHOT") or str(DEFAULT_SNAPSHOT)
        if name == "demo":
            from addsup.facts.demo import build_store

            store, companies = build_store()
            return cls(store, companies, "demo (invented companies, not official data)")
        path = Path(name)
        if not path.is_dir():
            raise FileNotFoundError(
                f"no snapshot at {path}. Take one with scripts/snapshot.py, or use "
                "--snapshot demo for the invented demo companies."
            )
        snap = Snapshot(path)
        return cls(snap.store(), snap.companies(), path.name)

    def resolve_company(self, query: str) -> list[Company]:
        return self.companies.search(query)

    def history(
        self, company: str, metric: str, period: str, as_of: datetime | None = None
    ) -> FactHistory:
        c = self.companies.resolve(company)
        if c is None:
            raise LookupError(f"unknown company: {company}")
        if metric not in METRICS:
            raise LookupError(f"unknown metric: {metric}; one of {', '.join(METRICS)}")
        spec = parse_period(period)
        resolver = Resolver(self.store, c.cik, as_of)
        hist = resolver.history(METRICS[metric], spec)
        as_of_text = as_of.isoformat() if as_of else None
        if hist is None:
            filed_later = as_of is not None and Resolver(self.store, c.cik, None).history(
                METRICS[metric], spec
            )
            msg = (
                "nothing was filed yet at the as-of time"
                if filed_later
                else "no filed value for this metric and period"
            )
            return FactHistory(
                company=c.ticker,
                cik=c.cik,
                metric=metric,
                period=spec.label,
                as_of=as_of_text,
                tag=None,
                unit=None,
                versions=[],
                message=msg,
            )
        versions = []
        for v in hist.versions:
            basis = hist.basis_of(v) if not v.suspect else Basis.ONLY_VERSION
            versions.append(
                FactVersion(
                    value=str(v.value),
                    kind=v.kind.value,
                    basis="suspect" if v.suspect else basis.value,
                    suspect=v.suspect,
                    fact=fact_ref(v.first, metric, spec.label, basis.value),
                    also_filed_in=[r.accn for r in v.rows[1:]],
                )
            )
        return FactHistory(
            company=c.ticker,
            cik=c.cik,
            metric=metric,
            period=spec.label,
            as_of=as_of_text,
            tag=hist.tag,
            unit=hist.unit,
            versions=versions,
        )

    def facts(self, company: str, period: str, as_of: datetime | None = None) -> list[FactHistory]:
        return [self.history(company, m, period, as_of) for m in METRICS]

    def verify_claims(
        self,
        claims: Iterable[Claim | Mapping[str, Any]],
        as_of: datetime | None = None,
        basis: BasisRequest | None = None,
    ) -> Report:
        parsed = [c if isinstance(c, Claim) else Claim.model_validate(c) for c in claims]
        checker = Checker(self.store, self.companies)
        return build_report(
            checker.check_all(parsed, as_of, basis), snapshot=self.snapshot, as_of=as_of
        )

    def verify_figures(
        self,
        figures: Iterable[Mapping[str, Any]],
        company: str | None = None,
        period: str | None = None,
        as_of: datetime | None = None,
    ) -> Report:
        return self.verify_claims(from_figures(figures, company, period), as_of)

    def verify_text(
        self,
        text: str,
        company: str | None = None,
        period: str | None = None,
        as_of: datetime | None = None,
        model: JsonModel | None = None,
        basis: BasisRequest | None = None,
        tiebreak: TieBreaker | None = None,
    ) -> Report:
        """``tiebreak``: the trained linker for numbers the rules left unbound (T508); it is
        passed only when the registered win rule said so, and its claims say so."""
        ext = (
            from_text(text, model, company, period)
            if model is not None
            else from_text_rules(text, company, period, self.companies)
        )
        checker = Checker(self.store, self.companies)
        verdicts = checker.check_all(ext.claims, as_of, basis)
        unbound = ext.unbound
        if tiebreak is not None:
            linked, unbound = tiebreak.link(self, text, unbound, company, as_of)
            verdicts += [
                v.model_copy(update={"note": "bound by the linker model, not by the rules"})
                for v in checker.check_all(linked, as_of, basis)
            ]
            verdicts.sort(key=lambda v: v.claim.span.start if v.claim.span else 0)
        return build_report(verdicts, unbound, snapshot=self.snapshot, as_of=as_of)
