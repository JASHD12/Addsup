"""Turn figures or free text into claims (T106).

- :func:`from_figures` builds claims from a structured figures list (no model).
- :func:`scan_numbers` finds every number in a text, also one written in words, with its
  scale, currency and percent sign.
- :func:`from_text_rules` binds numbers to metric, period and company by rules (no model).
- :func:`from_text` asks a model for claims under a JSON schema, then runs the number scan so
  that every number is either in a claim or listed as unbound.

Years, quarter labels and form names are context, not figures; they are listed apart.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict

from addsup.facts.concepts import DERIVED, METRICS
from addsup.facts.snapshot import CompanyIndex
from addsup.verify.claims import BasisRequest, Claim, ClaimUnit, Kind, Scale, Span

SCALE_WORDS: dict[str, Scale] = {
    "trillion": Scale.BILLION,
    "tn": Scale.BILLION,  # handled by multiplying the value
    "billion": Scale.BILLION,
    "bn": Scale.BILLION,
    "b": Scale.BILLION,
    "million": Scale.MILLION,
    "mn": Scale.MILLION,
    "mm": Scale.MILLION,
    "m": Scale.MILLION,
    "thousand": Scale.THOUSAND,
    "k": Scale.THOUSAND,
}

WORD_VALUES = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
}

MINUS = "\u2212"
_SCALE_RE = r"(?P<scale>trillion|billion|million|thousand|bn|tn|mn|mm|[bmk])"
NUMBER = re.compile(
    r"(?<![\w.])(?P<neg>\(|-|\u2212)?\s?(?P<cur>US\$|\$|USD\s?)?\s?"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?P<close>\))?"
    r"(?:\s?" + _SCALE_RE + r"\b)?"
    r"(?:\s?(?P<pct>%|percent\b|per\s?cent\b|percentage points?\b|pp\b))?",
    re.IGNORECASE,
)
WORD_NUMBER = re.compile(
    r"\b(?P<words>(?:"
    + "|".join(WORD_VALUES)
    + r")(?:[\s-](?:"
    + "|".join(WORD_VALUES)
    + r"))*)\s(?P<scale>trillion|billion|million|thousand|percent|per cent)\b",
    re.IGNORECASE,
)
PERIOD = re.compile(
    r"\b(?:(?P<q>Q[1-4])\s?(?:of\s)?(?:FY|fiscal\s(?:year\s)?)?\s?'?(?P<qy>\d{2,4})"
    r"|(?P<ord>first|second|third|fourth)\squarter\sof\s(?:fiscal\s(?:year\s)?|FY\s?)?"
    r"(?P<oy>\d{4})"
    r"|(?:FY|fiscal\s(?:year\s)?)\s?'?(?P<fy>\d{2,4})"
    r"|(?:in|for|during|of)\s(?P<y>(?:19|20)\d{2})\b)",
    re.IGNORECASE,
)
FORM = re.compile(r"\b(?:Form\s)?(?:10-K|10-Q|8-K|20-F|40-F|S-1)(?:/A)?\b", re.IGNORECASE)
CONTEXT_YEAR = re.compile(r"^(?:19|20)\d{2}$")
GROWTH_WORDS = re.compile(
    r"\b(grew|growth|rose|increased?|up|declined?|fell|decreased?|down|jumped|dropped)\b",
    re.IGNORECASE,
)
DOWN_WORDS = re.compile(r"\b(declined?|fell|decreased?|down|dropped)\b", re.IGNORECASE)
FIRST_WORDS = re.compile(
    r"\b(as (?:first|originally) reported|originally reported|"
    r"before the (?:stock )?split|pre-split)\b",
    re.IGNORECASE,
)
RESTATED_WORDS = re.compile(
    r"\b(as restated|restated|split[- ]adjusted|adjusted for the "
    r"(?:stock )?split|post-split)\b",
    re.IGNORECASE,
)
PER_SHARE = re.compile(r"\b(per (?:diluted )?share|eps)\b", re.IGNORECASE)
SHARES_AFTER = re.compile(r"^\s*(?:diluted\s|common\s)?shares\b", re.IGNORECASE)
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4}


class NumberMention(BaseModel):
    """One number found in a text."""

    model_config = ConfigDict(frozen=True)

    start: int
    end: int
    text: str
    value: Decimal
    digits: str
    scale: Scale = Scale.ONE
    currency: bool = False
    percent: bool = False
    negative: bool = False
    context: bool = False  # a year, a quarter label or part of a form name


class Extraction(BaseModel):
    claims: list[Claim]
    unbound: list[NumberMention]
    context: list[NumberMention]


def scan_numbers(text: str) -> list[NumberMention]:
    """Every number in the text, in order. Form names and years are marked as context."""
    forms = [(m.start(), m.end()) for m in FORM.finditer(text)]
    periods = [(m.start(), m.end()) for m in PERIOD.finditer(text)]
    out: list[NumberMention] = []
    for m in NUMBER.finditer(text):
        raw = m.group("num")
        end = m.end()
        if any(a <= m.start("num") < b for a, b in forms):
            continue
        scale_word = (m.group("scale") or "").lower()
        # A one-letter scale must touch the number or be capital ("5m", "5 B"), not a word.
        if scale_word in ("b", "m", "k") and not _short_scale_ok(text, m):
            scale_word = ""
            end = m.end("num") + (1 if m.group("close") else 0)
        if m.group("pct"):
            end = m.end()
        scale = SCALE_WORDS.get(scale_word, Scale.ONE)
        try:
            value = Decimal(raw.replace(",", ""))
        except InvalidOperation:
            continue
        if scale_word in ("trillion", "tn"):
            value *= 1000
        negative = bool(m.group("neg") == "(" and m.group("close")) or m.group("neg") in (
            "-",
            MINUS,
        )
        in_period = any(a <= m.start("num") < b for a, b in periods)
        is_context = (
            not m.group("cur")
            and not scale_word
            and not m.group("pct")
            and ("." not in raw)
            and (in_period or bool(CONTEXT_YEAR.match(raw)))
        )
        out.append(
            NumberMention(
                start=m.start(),
                end=end,
                text=text[m.start() : end].strip(),
                value=-value if negative else value,
                digits=raw,
                scale=scale,
                currency=bool(m.group("cur")),
                percent=bool(m.group("pct")),
                negative=negative,
                context=is_context,
            )
        )
    for m in WORD_NUMBER.finditer(text):
        total = sum(WORD_VALUES[w.lower()] for w in re.split(r"[\s-]", m.group("words")))
        word = m.group("scale").lower()
        pct = word in ("percent", "per cent")
        out.append(
            NumberMention(
                start=m.start(),
                end=m.end(),
                text=m.group(0),
                value=Decimal(total),
                digits=str(total),
                scale=Scale.ONE if pct else SCALE_WORDS[word],
                percent=pct,
            )
        )
    out.sort(key=lambda n: n.start)
    return out


def _short_scale_ok(text: str, m: re.Match[str]) -> bool:
    s = m.group("scale")
    gap = m.start("scale") - m.end("num") - (1 if m.group("close") else 0)
    return gap == 0 or s.isupper()


@dataclass
class _Alias:
    start: int
    end: int
    metric: str
    loss: bool = False


@dataclass
class _Context:
    company: str | None = None
    period: str | None = None
    aliases: list[_Alias] = field(default_factory=list)


def _aliases(sentence: str) -> list[_Alias]:
    table: list[tuple[str, str]] = []
    for d in DERIVED.values():
        table += [(a, d.name) for a in d.aliases]
    for m in METRICS.values():
        table += [(a, m.name) for a in m.aliases]
    table.sort(key=lambda t: -len(t[0]))
    taken: list[tuple[int, int]] = []
    found: list[_Alias] = []
    low = sentence.lower()
    for alias, metric in table:
        for hit in re.finditer(r"\b" + re.escape(alias) + r"\b", low):
            if any(a < hit.end() and hit.start() < b for a, b in taken):
                continue
            taken.append((hit.start(), hit.end()))
            found.append(_Alias(hit.start(), hit.end(), metric, loss="loss" in alias))
    found.sort(key=lambda a: a.start)
    return found


def _period_label(m: re.Match[str]) -> str:
    def year(t: str) -> int:
        y = int(t)
        return y + 2000 if y < 100 else y

    if m.group("q"):
        return f"{m.group('q').upper()} FY{year(m.group('qy'))}"
    if m.group("ord"):
        return f"Q{ORDINALS[m.group('ord').lower()]} FY{year(m.group('oy'))}"
    if m.group("fy"):
        return f"FY{year(m.group('fy'))}"
    return f"FY{year(m.group('y'))}"


def _sentences(text: str) -> Iterable[tuple[int, str]]:
    pos = 0
    for part in re.split(r"(?<=[.!?;])\s+(?=[A-Z(\"'])|\n+", text):
        idx = text.find(part, pos)
        if idx < 0:
            idx = pos
        yield idx, part
        pos = idx + len(part)


def _companies_in(sentence: str, companies: CompanyIndex | None) -> list[tuple[int, str]]:
    if companies is None:
        return []
    out = []
    for m in re.finditer(r"\b[A-Z][A-Z.\-]{0,5}\b", sentence):
        c = companies.resolve(m.group(0))
        if c is not None and len(m.group(0)) >= 2:
            out.append((m.start(), c.ticker))
    for c in companies:
        if len(c.name) < 4:
            continue
        base = re.sub(
            r"\b(corp|corporation|inc|co|ltd|plc|company|holdings)\b\.?",
            "",
            c.name,
            flags=re.IGNORECASE,
        ).strip(" ,.")
        if len(base) >= 4:
            for m in re.finditer(r"\b" + re.escape(base) + r"\b", sentence, re.IGNORECASE):
                out.append((m.start(), c.ticker))
    return sorted(out)


def from_text_rules(
    text: str,
    company: str | None = None,
    period: str | None = None,
    companies: CompanyIndex | None = None,
) -> Extraction:
    """Bind numbers to claims by rules. Unbound numbers are listed, never guessed."""
    claims: list[Claim] = []
    unbound: list[NumberMention] = []
    context: list[NumberMention] = []
    ctx = _Context(company=company, period=period)
    mentions = scan_numbers(text)
    for s_start, sentence in _sentences(text):
        s_end = s_start + len(sentence)
        in_sentence = [n for n in mentions if s_start <= n.start < s_end]
        aliases = _aliases(sentence)
        periods = [(m.start() + s_start, _period_label(m)) for m in PERIOD.finditer(sentence)]
        firms = [(p + s_start, t) for p, t in _companies_in(sentence, companies)]
        basis: BasisRequest | None = None
        if FIRST_WORDS.search(sentence):
            basis = BasisRequest.FIRST_REPORTED
        elif RESTATED_WORDS.search(sentence):
            basis = BasisRequest.RESTATED
        for n in in_sentence:
            if n.context:
                context.append(n)
                continue
            claim = _bind(n, sentence, s_start, aliases, periods, firms, ctx, basis)
            if claim is None:
                unbound.append(n)
            else:
                claims.append(claim)
        if periods:
            ctx.period = periods[0][1]
        if firms:
            ctx.company = firms[-1][1]
    return Extraction(claims=claims, unbound=unbound, context=context)


def _nearest(start: int, end: int, items: list[tuple[int, str]]) -> str | None:
    """The item closest to the span [start, end); a tie goes to the one before."""
    best: tuple[int, int, str] | None = None
    for p, t in items:
        gap = (start - p) if p <= start else (p - end)
        key = (gap, 0 if p <= start else 1, t)
        if best is None or key < best:
            best = key
    return best[2] if best else None


def _bind(
    n: NumberMention,
    sentence: str,
    s_start: int,
    aliases: list[_Alias],
    periods: list[tuple[int, str]],
    firms: list[tuple[int, str]],
    ctx: _Context,
    basis: BasisRequest | None,
) -> Claim | None:
    rel = n.start - s_start
    before = [a for a in aliases if a.end <= rel]
    after = [a for a in aliases if a.start >= rel + len(n.text)]
    alias = before[-1] if before else (after[0] if after else None)
    if alias is None:
        return None
    metric = alias.metric
    unit = ClaimUnit.USD
    kind = Kind.LEVEL
    value = n.value
    tail = sentence[rel + len(n.text) :]
    if n.percent:
        unit = ClaimUnit.PERCENT
        if metric in DERIVED and DERIVED[metric].denominator is not None:
            kind = Kind.RATIO
        else:
            kind = Kind.CHANGE_PCT
            if metric == "revenue":
                metric = "revenue_growth"
            window = sentence[max(0, (before[-1].start if before else rel) - 5) : rel]
            if DOWN_WORDS.search(window) and value > 0:
                value = -value
    elif metric in DERIVED:
        return None  # a margin or growth without a percent sign
    elif PER_SHARE.search(sentence[max(0, rel - 40) : rel + len(n.text) + 30]) and (
        metric in ("eps_diluted", "net_income")
    ):
        metric, unit = "eps_diluted", ClaimUnit.USD_PER_SHARE
    elif metric == "shares_outstanding" or SHARES_AFTER.match(tail):
        metric, unit = "shares_outstanding", ClaimUnit.SHARES
    if (
        METRICS.get(metric) is not None
        and METRICS[metric].unit.value != unit.value
        and (kind is Kind.LEVEL)
    ):
        unit = ClaimUnit(METRICS[metric].unit.value)
    if alias.loss and kind is Kind.LEVEL and value > 0:
        value = -value
    period = _nearest(n.start, n.end, periods) or ctx.period
    company = _nearest(n.start, n.end, firms) or ctx.company
    if period is None or company is None:
        return None
    return Claim(
        company=company,
        metric=metric,
        period=period,
        value=value,
        value_text=n.digits,
        unit=unit,
        scale=n.scale,
        kind=kind,
        basis=basis,
        span=Span(start=n.start, end=n.end, text=n.text),
    )


def from_figures(
    figures: Iterable[Mapping[str, Any]], company: str | None = None, period: str | None = None
) -> list[Claim]:
    """Claims from a figures list: {metric, period, value, unit, scale, company, basis}."""
    out = []
    for f in figures:
        metric = str(f["metric"])
        raw = str(f["value"]).replace(",", "")
        default_unit = METRICS[metric].unit.value if metric in METRICS else "percent"
        kind = f.get("kind") or (
            "level"
            if metric in METRICS
            else (
                "change_pct"
                if DERIVED.get(metric) and DERIVED[metric].denominator is None
                else "ratio"
            )
        )
        out.append(
            Claim(
                company=str(f.get("company") or company),
                metric=metric,
                period=str(f.get("period") or period),
                value=Decimal(raw),
                value_text=raw,
                unit=ClaimUnit(f.get("unit") or default_unit),
                scale=Scale(f.get("scale") or "one"),
                kind=Kind(kind),
                basis=BasisRequest(f["basis"]) if f.get("basis") else None,
                compare_period=f.get("compare_period"),
            )
        )
    return out


JsonModel = Callable[[str, dict[str, Any]], dict[str, Any]]

EXTRACT_PROMPT = """Extract every financial figure from the text below as claims.
For each number that states one of these metrics, give: company (ticker), metric, period
(FY2024 or Q3 FY2024), value exactly as written (digits only), unit (USD, USD/shares,
shares, percent), scale (one, thousand, million, billion), kind (level, change_pct, ratio),
basis (first_reported, restated or null) and the exact text of the number.
Metrics: {metrics}.
Default company: {company}. Default period: {period}.
Text:
<<<
{text}
>>>"""


def claims_schema() -> dict[str, Any]:
    item = {
        "type": "object",
        "properties": {
            "company": {"type": "string"},
            "metric": {"type": "string", "enum": [*METRICS, *DERIVED]},
            "period": {"type": "string"},
            "value": {"type": "string"},
            "unit": {"type": "string", "enum": [u.value for u in ClaimUnit]},
            "scale": {"type": "string", "enum": [s.value for s in Scale]},
            "kind": {"type": "string", "enum": [k.value for k in Kind]},
            "basis": {"type": ["string", "null"], "enum": ["first_reported", "restated", None]},
            "text": {"type": "string"},
        },
        "required": ["company", "metric", "period", "value", "unit", "scale", "kind", "text"],
    }
    return {
        "type": "object",
        "properties": {"claims": {"type": "array", "items": item}},
        "required": ["claims"],
    }


def from_text(
    text: str, model: JsonModel, company: str | None = None, period: str | None = None
) -> Extraction:
    """Claims from a model under a JSON schema; the number scan lists what it missed."""
    prompt = EXTRACT_PROMPT.format(
        metrics=", ".join([*METRICS, *DERIVED]),
        company=company or "none",
        period=period or "none",
        text=text,
    )
    raw = model(prompt, claims_schema())
    mentions = scan_numbers(text)
    claims: list[Claim] = []
    used: set[int] = set()
    for item in raw.get("claims", []):
        try:
            claim = from_figures([item], company, period)[0]
        except (KeyError, ValueError, InvalidOperation):
            continue
        hit = _locate(item.get("text") or "", claim.value, mentions, used)
        if hit is not None:
            used.add(hit.start)
            claim = claim.model_copy(
                update={"span": Span(start=hit.start, end=hit.end, text=hit.text)}
            )
        claims.append(claim)
    unbound = [n for n in mentions if not n.context and n.start not in used]
    context = [n for n in mentions if n.context]
    return Extraction(claims=claims, unbound=unbound, context=context)


def _locate(
    text: str, value: Decimal, mentions: list[NumberMention], used: set[int]
) -> NumberMention | None:
    for n in mentions:
        if n.start in used or n.context:
            continue
        if (text and text in n.text) or abs(n.value) == abs(value):
            return n
    return None
