"""The checker's own rules as a linker (Study 2, baseline 1; and ``addsup link``).

Masked task: given a sentence with one number replaced by ``[NUM]`` and the fact keys of the
company visible at the as-of time, rank the keys. The rules score a key by whether the
metric named next to the mask is the key's metric, whether the period named in the sentence
is the key's period, and whether the unit fits (per share, shares, currency). Unmasked
(``addsup link``): the number's value is used as well.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from addsup.facts.concepts import metric_for_tag
from addsup.verify.extract import PER_SHARE, PERIOD, _aliases, _period_label, scan_numbers
from addsup.verify.resolve import Resolver
from addsup.verify.tolerance import level_matches

if TYPE_CHECKING:
    from addsup.service import Service

MASK = "[NUM]"


@dataclass(frozen=True)
class FactKey:
    tag: str
    period: str
    unit: str

    def text(self) -> str:
        m = metric_for_tag(self.tag)
        return f"{m.label if m else self.tag} {self.period} {self.unit}"


def score_key(
    sentence: str,
    key: FactKey,
    value: Decimal | None = None,
    scale: Decimal = Decimal(1),
    written: str | None = None,
    key_values: Sequence[Decimal] = (),
) -> float:
    pos = sentence.find(MASK) if MASK in sentence else -1
    aliases = _aliases(sentence)
    metric = metric_for_tag(key.tag)
    score = 0.0
    if metric is not None and aliases:
        if pos >= 0:
            before = [a for a in aliases if a.end <= pos]
            near = before[-1] if before else aliases[0]
        else:
            near = aliases[0]
        if near.metric == metric.name:
            score += 3.0
        elif any(a.metric == metric.name for a in aliases):
            score += 1.0
    periods = [_period_label(m) for m in PERIOD.finditer(sentence)]
    if key.period in periods:
        score += 2.0 if periods[0] == key.period else 1.0
    per_share = bool(PER_SHARE.search(sentence))
    if per_share == (key.unit == "USD/shares"):
        score += 0.5
    if re.search(r"\bshares\b", sentence, re.IGNORECASE) and key.unit == "shares":
        score += 0.5
    if (
        value is not None
        and written is not None
        and any(level_matches(value, written, scale, v) for v in key_values)
    ):
        score += 5.0
    return score


def rank_keys(sentence: str, keys: Sequence[FactKey]) -> list[tuple[FactKey, float]]:
    scored = [(k, score_key(sentence, k)) for k in keys]
    return sorted(scored, key=lambda kv: (-kv[1], kv[0].tag, kv[0].period))


def visible_keys(
    service: Service, cik: int, as_of: datetime | None
) -> dict[FactKey, list[Decimal]]:
    resolver = Resolver(service.store, cik, as_of)
    out: dict[FactKey, list[Decimal]] = {}
    for _metric, label, hist in resolver.all_histories():
        key = FactKey(hist.tag, label, hist.unit)
        out.setdefault(key, []).extend(v.value for v in hist.usable)
    return out


def link_text(
    service: Service, text: str, company: str, as_of: datetime | None = None, top: int = 5
) -> list[dict[str, Any]]:
    c = service.companies.resolve(company)
    if c is None:
        raise LookupError(f"unknown company: {company}")
    keys = visible_keys(service, c.cik, as_of)
    out = []
    for n in scan_numbers(text):
        if n.context:
            continue
        masked = text[: n.start] + MASK + text[n.end :]
        scored = sorted(
            (
                (k, score_key(masked, k, n.value, n.scale.factor, n.digits, vals))
                for k, vals in keys.items()
            ),
            key=lambda kv: (-kv[1], kv[0].tag, kv[0].period),
        )
        out.append(
            {
                "number": n.text,
                "candidates": [
                    {"tag": k.tag, "period": k.period, "unit": k.unit, "score": s}
                    for k, s in scored[:top]
                ],
            }
        )
    return out
