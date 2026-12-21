"""T108: a seeded set of sentences built from facts, half changed in six known ways, and
detection and false-alarm rates with Wilson intervals for each checker.

Changes: ``digit`` (the second significant digit moved by 3), ``scale`` (billion and
million swapped), ``period`` (the value of another fiscal year), ``company`` (the value of
another company), ``basis`` (the other filed version under a stated basis), ``sign``.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from addsup.facts.concepts import METRICS
from addsup.facts.coverage import last_complete_year
from addsup.facts.periods import PeriodSpec
from addsup.facts.snapshot import CompanyIndex
from addsup.facts.versions import History
from addsup.service import Service
from addsup.stats import wilson
from addsup.verify.claims import Status
from addsup.verify.resolve import Resolver

KINDS = ("digit", "scale", "period", "company", "basis", "sign")
SEED = 20261221


@dataclass(frozen=True)
class Item:
    id: str
    company: str
    metric: str
    period: str
    text: str
    changed: bool
    kind: str  # "none" or one of KINDS
    true_value: str
    written_value: str


def _fmt(value: Decimal, unit: str, scale: str | None = None) -> tuple[str, str]:
    """Write a value with four significant digits; return (text, scale word used)."""
    neg = value < 0
    v = abs(value)
    if unit == "USD/shares":
        body = f"${v:.2f}"
        return ("-" if neg else "") + body, "one"
    if scale is None:
        scale = "billion" if v >= Decimal(10**9) else "million"
    div = Decimal(10**9) if scale == "billion" else Decimal(10**6)
    x = v / div
    digits = max(0, 3 - x.adjusted())
    num = f"{x:.{digits}f}"
    if unit == "shares":
        return ("-" if neg else "") + f"{num} {scale}", scale
    return ("-" if neg else "") + f"${num} {scale}", scale


def _sentence(name: str, metric: str, fy: int, value_text: str, basis: str | None) -> str:
    label = METRICS[metric].label.lower()
    lead = {"first_reported": "As first reported, ", "restated": "As restated, "}.get(
        basis or "", ""
    )
    if metric == "shares_outstanding":
        core = f"{name} had {value_text} shares outstanding at the end of fiscal {fy}."
    elif metric == "eps_diluted":
        core = f"{name} reported diluted earnings per share of {value_text} for fiscal {fy}."
    else:
        core = f"{name} reported {label} of {value_text} for fiscal {fy}."
    return lead + (core[0].lower() + core[1:] if lead else core)


def _move_digit(value: Decimal) -> Decimal:
    v = abs(value)
    exp = v.adjusted() - 1  # second significant digit
    unit = Decimal(1).scaleb(exp)
    digit = int((v / unit) % 10)
    new = v + unit * (3 if digit < 7 else -3)
    return -new if value < 0 else new


def build(service: Service, ciks: Iterable[int], n: int = 1000, seed: int = SEED) -> list[Item]:
    rng = random.Random(seed)
    facts: list[tuple[int, str, int, History]] = []
    for cik in ciks:
        last = last_complete_year(service.store, cik, None)
        if last is None:
            continue
        r = Resolver(service.store, cik, None)
        for metric in METRICS.values():
            for fy in range(last - 2, last + 1):
                h = r.history(metric, PeriodSpec(fy))
                if h is not None and h.usable:
                    facts.append((cik, metric.name, fy, h))
    if not facts:
        return []
    names = {c.cik: c for c in service.companies}
    by_metric_fy: dict[tuple[str, int], list[tuple[int, Decimal]]] = {}
    by_cik_metric: dict[tuple[int, str], dict[int, Decimal]] = {}
    for cik, m, fy, h in facts:
        by_metric_fy.setdefault((m, fy), []).append((cik, h.usable[-1].value))
        by_cik_metric.setdefault((cik, m), {})[fy] = h.usable[-1].value
    items: list[Item] = []
    i = 0
    while len(items) < n and i < n * 20:
        i += 1
        cik, m, fy, h = facts[rng.randrange(len(facts))]
        company = names.get(cik)
        name = company.name.title() if company else str(cik)
        ticker = company.ticker if company else str(cik)
        unit = METRICS[m].unit.value
        true = h.usable[-1].value
        changed = len(items) % 2 == 1
        kind = KINDS[(len(items) // 2) % len(KINDS)] if changed else "none"
        basis: str | None = None
        written = true
        scale: str | None = None
        if kind == "digit":
            written = _move_digit(true)
        elif kind == "scale":
            if unit == "USD/shares":
                continue
            # The same digits under the other scale word.
            right = "billion" if abs(true) >= Decimal(10**9) else "million"
            scale = "million" if right == "billion" else "billion"
            factor = Decimal(1000) if right == "billion" else Decimal("0.001")
            written = true / factor
        elif kind == "period":
            others = [
                v
                for y, v in by_cik_metric[(cik, m)].items()
                if y != fy and abs(v - true) > abs(true) * Decimal("0.02")
            ]
            if not others:
                continue
            written = others[0]
        elif kind == "company":
            others = [
                v
                for c, v in by_metric_fy.get((m, fy), [])
                if c != cik and abs(v - true) > abs(true) * Decimal("0.02")
            ]
            if not others:
                continue
            written = rng.choice(others)
        elif kind == "basis":
            if len(h.usable) < 2 or abs(h.usable[0].value - true) <= abs(true) * Decimal("0.01"):
                continue
            basis = "restated"
            written = h.usable[0].value
        elif kind == "sign":
            if true == 0:
                continue
            written = -true
        text_value, _ = _fmt(written, unit, scale)
        if kind == "none" and rng.random() < 0.3 and len(h.usable) > 1:
            basis = rng.choice(["first_reported", "restated"])
            written = h.usable[0].value if basis == "first_reported" else true
            text_value, _ = _fmt(written, unit)
        items.append(
            Item(
                id=f"s{len(items):04d}",
                company=ticker,
                metric=m,
                period=f"FY{fy}",
                text=_sentence(name, m, fy, text_value, basis),
                changed=changed,
                kind=kind,
                true_value=str(true),
                written_value=str(written),
            )
        )
    return items


Flagger = Callable[[Item], bool]


def our_checker(service: Service) -> Flagger:
    def flag(item: Item) -> bool:
        report = service.verify_text(item.text, company=item.company, period=item.period)
        return any(v.status is Status.CONTRADICTED for v in report.verdicts)

    return flag


def _company_values(service: Service, ticker: str) -> dict[str, float]:
    c = service.companies.resolve(ticker)
    if c is None:
        return {}
    out: dict[str, float] = {}
    for metric, label, hist in Resolver(service.store, c.cik, None).all_histories():
        for j, v in enumerate(hist.usable):
            out[f"{metric.name} {label} v{j}"] = float(v.value)
    return out


def crossfoot_checker(service: Service) -> Flagger:
    """crossfoot (MIT) given all filed values of the company as one source record."""
    import crossfoot  # type: ignore[import-untyped,unused-ignore]

    def flag(item: Item) -> bool:
        fields: dict[str, float] = dict(_company_values(service, item.company))
        fields["fiscal_year"] = float(item.period[2:])  # years are context, as in addsup
        return not bool(crossfoot.check(item.text, [{"id": "F", "fields": fields}]).passed)

    return flag


def numaudit_checker(service: Service) -> Flagger:
    """numaudit (MIT) with a pool of the company's values at every scale, because it does
    not apply scale words itself (stated in the report)."""
    from numaudit.audit import Pool, audit_text  # type: ignore[import-untyped,unused-ignore]

    def flag(item: Item) -> bool:
        vals = list(_company_values(service, item.company).values())
        pool = Pool([v / d for v in vals for d in (1, 1e3, 1e6, 1e9)])
        findings, _ = audit_text(item.text, pool, allowed={float(item.period[2:])})
        return any(f.status == "unsourced" for f in findings)

    return flag


JUDGE_PROMPT = """You check numbers against filed facts. Facts of {company}:
{facts}
Sentence: {text}
Is every number in the sentence right?
Answer with JSON {{"correct": true}} or {{"correct": false}}."""


def model_judge(
    service: Service, model: Callable[[str, dict[str, Any]], dict[str, Any]]
) -> Flagger:
    schema = {
        "type": "object",
        "properties": {"correct": {"type": "boolean"}},
        "required": ["correct"],
    }

    def flag(item: Item) -> bool:
        facts = "\n".join(
            f"- {k}: {v:,.2f}" for k, v in _company_values(service, item.company).items()
        )
        out = model(JUDGE_PROMPT.format(company=item.company, facts=facts, text=item.text), schema)
        return not bool(out.get("correct", True))

    return flag


def evaluate(items: list[Item], flaggers: dict[str, Flagger]) -> dict[str, Any]:
    out: dict[str, Any] = {"items": len(items), "changed": sum(i.changed for i in items)}
    for name, flag in flaggers.items():
        flags = [flag(i) for i in items]
        res: dict[str, Any] = {}
        changed = [f for f, i in zip(flags, items, strict=True) if i.changed]
        clean = [f for f, i in zip(flags, items, strict=True) if not i.changed]
        res["detection"] = _rate(sum(changed), len(changed))
        res["false_alarm"] = _rate(sum(clean), len(clean))
        res["by_kind"] = {}
        for kind in KINDS:
            ks = [f for f, i in zip(flags, items, strict=True) if i.kind == kind]
            res["by_kind"][kind] = _rate(sum(ks), len(ks))
        out[name] = res
    return out


def _rate(k: int, n: int) -> dict[str, float | int]:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": k / n if n else 0.0, "low": lo, "high": hi}


def save(items: list[Item], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(asdict(i)) + "\n" for i in items))


def load(path: Path) -> list[Item]:
    return [Item(**json.loads(line)) for line in path.read_text().splitlines() if line]


def companies_of(index: CompanyIndex) -> list[int]:
    return sorted(c.cik for c in index)
