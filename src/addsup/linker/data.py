"""The linker data set (T501): masked numbers from inline XBRL reports.

An inline XBRL (iXBRL) report is the HTML of a 10-K or 10-Q in which each reported number
is wrapped in an ``ix:nonFraction`` element naming its concept, context (period, and
dimensions if any) and unit. Each such number becomes one item: the sentence or table row
around it with the number replaced by ``[NUM]``, and its fact key (tag, fiscal period,
unit), plus scale, sign and the filing's accession number.

Version 1 keeps standard ``us-gaap`` tags without dimensions. Rule 11: items from the study
companies are refused by :func:`split`, and :func:`check_separation` fails on a leak.

Only the standard library parses the HTML, so building the data set needs no extra package.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path

from addsup.facts.periods import FiscalCalendar, is_annual, is_quarter
from addsup.linker.rules import MASK, FactKey

BLOCK = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "br", "section"}
CELL = {"td", "th"}
STANDARD_PREFIX = "us-gaap:"


@dataclass(frozen=True)
class Item:
    id: str
    cik: int
    accn: str
    fy: int
    text: str  # the block with the number masked
    span_start: int  # where [NUM] starts in text
    tag: str
    period: str  # FY2024, Q3 FY2024
    unit: str  # USD, USD/shares, shares, pure
    scale: int  # power of ten of the ix scale attribute
    sign: str  # "" or "-"
    value: str  # the displayed number, before scale and sign
    form: str
    kind: str  # "sentence" or "row"

    def key(self) -> FactKey:
        return FactKey(self.tag, self.period, self.unit)


@dataclass
class _Context:
    start: date | None = None
    end: date | None = None
    dimensional: bool = False


@dataclass
class _Fact:
    name: str
    context: str
    unit: str
    scale: int
    sign: str
    start: int  # offset in the flat text
    end: int
    value: str


class _Parser(HTMLParser):
    """Flattens the report to text (blocks on lines, cells separated by ' | ') and records
    where each ``ix:nonFraction`` sits. Text inside ``ix:header`` is not shown."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.size = 0
        self.hidden = 0
        self.facts: list[_Fact] = []
        self.open_fact: list[tuple[dict[str, str], int, list[str]]] = []
        self.contexts: dict[str, _Context] = {}
        self.units: dict[str, list[str]] = {}
        self.cur_context: str | None = None
        self.cur_unit: str | None = None
        self.unit_part = "num"
        self.field: str | None = None
        self.dei: dict[str, str] = {}
        self.dei_open: str | None = None

    def _emit(self, s: str) -> None:
        if self.hidden:
            return
        self.out.append(s)
        self.size += len(s)
        for _, _, buf in self.open_fact:
            buf.append(s)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if t == "ix:header":
            self.hidden += 1
        elif t == "xbrli:context":
            self.cur_context = a.get("id", "")
            self.contexts[self.cur_context] = _Context()
        elif t in ("xbrli:segment", "xbrli:scenario", "xbrldi:explicitmember") and (
            self.cur_context
        ):
            self.contexts[self.cur_context].dimensional = True
        elif t in ("xbrli:startdate", "xbrli:enddate", "xbrli:instant", "xbrli:measure"):
            self.field = t
        elif t == "xbrli:unit":
            self.cur_unit = a.get("id", "")
            self.units[self.cur_unit] = []
            self.unit_part = "num"
        elif t == "xbrli:unitdenominator":
            self.unit_part = "den"
        elif t == "ix:nonnumeric" and a.get("name", "").startswith("dei:"):
            self.dei_open = a["name"][4:]
            self.dei[self.dei_open] = ""
        elif t == "ix:nonfraction":
            self.open_fact.append((a, self.size, []))
        if t in BLOCK:
            self._emit("\n")
        elif t in CELL:
            self._emit(" | ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "ix:header":
            self.hidden -= 1
        elif t == "xbrli:context":
            self.cur_context = None
        elif t == "xbrli:unit":
            self.cur_unit = None
        elif t in ("xbrli:startdate", "xbrli:enddate", "xbrli:instant", "xbrli:measure"):
            self.field = None
        elif t == "ix:nonnumeric":
            self.dei_open = None
        elif t == "ix:nonfraction" and self.open_fact:
            a, start, buf = self.open_fact.pop()
            value = "".join(buf)
            scale = a.get("scale", "0")
            self.facts.append(
                _Fact(
                    name=a.get("name", ""),
                    context=a.get("contextref", ""),
                    unit=a.get("unitref", ""),
                    scale=int(scale) if re.fullmatch(r"-?\d+", scale) else 0,
                    sign=a.get("sign", ""),
                    start=start,
                    end=self.size,
                    value=value.strip(),
                )
            )
        if t in BLOCK:
            self._emit("\n")

    def handle_data(self, data: str) -> None:
        if self.field and self.cur_context:
            ctx = self.contexts[self.cur_context]
            d = date.fromisoformat(data.strip()[:10])
            if self.field == "xbrli:startdate":
                ctx.start = d
            else:
                ctx.end = d
        elif self.field == "xbrli:measure" and self.cur_unit is not None:
            measure = data.strip().split(":")[-1]
            self.units[self.cur_unit].append(("/" if self.unit_part == "den" else "") + measure)
        if self.dei_open:
            self.dei[self.dei_open] += data
        self._emit(re.sub(r"\s+", " ", data))


def unit_name(parts: Sequence[str]) -> str:
    """['USD'] -> USD; ['USD', '/shares'] -> USD/shares; ['shares'] -> shares."""
    num = [p for p in parts if not p.startswith("/")]
    den = [p[1:] for p in parts if p.startswith("/")]
    return "/".join(num + den) if den else "".join(num)


def _shift_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def calendar_for(doc_fy: int, doc_end: date) -> FiscalCalendar:
    """The document's own fiscal calendar: its year end, and the same date in other years."""
    return FiscalCalendar({doc_fy + k: _shift_years(doc_end, k) for k in range(-6, 2)})


def period_label(
    start: date | None, end: date, cal: FiscalCalendar, form: str = "10-K"
) -> str | None:
    """FY2024 or Q3 FY2024 for a context, by the document's fiscal calendar; None for nine
    months, half years and other spans."""
    fy = next(
        (
            label
            for label in sorted(cal.year_ends)
            if (s := cal.year_start(label)) is not None
            and s <= end <= cal.year_ends[label] + timedelta(days=7)
        ),
        None,
    )
    if fy is None:
        return None
    year_end = cal.year_ends[fy]
    if start is None:
        if abs((year_end - end).days) <= 7:
            return f"FY{fy}"
        q = cal.quarter_of(end, fy)
        return f"Q{q} FY{fy}" if q else None
    days = (end - start).days + 1
    if is_annual(days):
        return f"FY{cal.label_for_end(end)}"
    if is_quarter(days):
        q = cal.quarter_of(end, fy)
        return f"Q{q} FY{fy}" if q else None
    return None


def _block(text: str, start: int, end: int) -> tuple[int, int]:
    """The line around a span; a long line is cut to its sentence."""
    lo = text.rfind("\n", 0, start) + 1
    hi = text.find("\n", end)
    hi = len(text) if hi < 0 else hi
    if hi - lo > 400 and " | " not in text[lo:hi]:
        s = max(text.rfind(". ", lo, start), lo - 2) + 2
        e = text.find(". ", end, hi)
        lo, hi = s, (hi if e < 0 else e + 1)
    return lo, hi


def items_from_ixbrl(html: str, accn: str, cik: int | None = None) -> list[Item]:
    p = _Parser()
    p.feed(html)
    p.close()
    text = "".join(p.out)
    doc_cik = cik if cik is not None else int(p.dei.get("EntityCentralIndexKey", "0").strip() or 0)
    form = p.dei.get("DocumentType", "").strip() or "10-K"
    try:
        doc_fy = int(p.dei.get("DocumentFiscalYearFocus", "").strip())
        doc_end = date.fromisoformat(p.dei.get("DocumentPeriodEndDate", "").strip()[:10])
    except ValueError:
        return []
    cal = calendar_for(doc_fy, doc_end)
    out: list[Item] = []
    for f in p.facts:
        if not f.name.startswith(STANDARD_PREFIX) or not f.value:
            continue
        ctx = p.contexts.get(f.context)
        if ctx is None or ctx.dimensional or ctx.end is None:
            continue
        label = period_label(ctx.start, ctx.end, cal, form)
        if label is None:
            continue
        lo, hi = _block(text, f.start, f.end)
        raw = text[lo:hi]
        s, e = f.start - lo, f.end - lo
        masked = re.sub(r"\s+", " ", raw[:s]).lstrip(" |") + MASK
        span = len(masked) - len(MASK)
        masked += re.sub(r"\s+", " ", raw[e:]).rstrip()
        kind = "row" if " | " in raw else "sentence"
        tag = f.name[len(STANDARD_PREFIX) :]
        unit = unit_name(p.units.get(f.unit, []))
        ident = hashlib.sha1(f"{accn}|{f.start}|{tag}".encode()).hexdigest()[:12]
        out.append(
            Item(
                ident,
                doc_cik,
                accn,
                doc_fy,
                masked,
                span,
                tag,
                label,
                unit,
                f.scale,
                f.sign,
                f.value,
                form,
                kind,
            )
        )
    return out


# -- splits --------------------------------------------------------------------------------


def _bucket(cik: int, salt: str = "addsup-linker") -> float:
    h = hashlib.sha256(f"{salt}:{cik}".encode()).hexdigest()
    return int(h[:8], 16) / 0xFFFFFFFF


@dataclass(frozen=True)
class Splits:
    train: list[Item]
    test_years: list[Item]  # seen companies, fiscal years after the cut
    test_companies: list[Item]  # companies never in train, any year


class LeakError(AssertionError):
    pass


def split(
    items: Iterable[Item],
    study_ciks: Iterable[int],
    last_train_year: int = 2024,
    unseen_share: float = 0.1,
) -> Splits:
    """By company and by fiscal year: a share of companies is held out whole; the rest
    trains on years up to ``last_train_year`` and is tested on later years. Items of
    study companies are dropped (rule 11)."""
    study = set(study_ciks)
    train, test_years, test_companies = [], [], []
    for it in items:
        if it.cik in study:
            continue
        if _bucket(it.cik) < unseen_share:
            test_companies.append(it)
        elif it.fy <= last_train_year:
            train.append(it)
        else:
            test_years.append(it)
    # A text seen in training is not a test item (boilerplate rows repeat across filings).
    seen = {it.text for it in train}
    test_years = [it for it in test_years if it.text not in seen]
    test_companies = [it for it in test_companies if it.text not in seen]
    s = Splits(train, test_years, test_companies)
    check_separation(s, study, last_train_year)
    return s


def check_separation(s: Splits, study_ciks: Iterable[int], last_train_year: int = 2024) -> None:
    study = set(study_ciks)
    every = s.train + s.test_years + s.test_companies
    if leaked := {it.cik for it in every} & study:
        raise LeakError(f"study companies in the linker data: {sorted(leaked)}")
    if shared := {it.cik for it in s.train} & {it.cik for it in s.test_companies}:
        raise LeakError(f"unseen-company test shares companies with train: {sorted(shared)}")
    if late := [it.id for it in s.train if it.fy > last_train_year]:
        raise LeakError(f"train holds fiscal years after {last_train_year}: {late[:5]}")
    if early := [it.id for it in s.test_years if it.fy <= last_train_year]:
        raise LeakError(f"year test holds fiscal years up to {last_train_year}: {early[:5]}")
    if dup := {it.text for it in s.train} & {it.text for it in s.test_companies + s.test_years}:
        raise LeakError(f"{len(dup)} identical texts in train and test")


def write_jsonl(items: Iterable[Item], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for it in items:
            fh.write(json.dumps(asdict(it)) + "\n")
            n += 1
    return n


def read_jsonl(path: Path) -> Iterator[Item]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield Item(**json.loads(line))
