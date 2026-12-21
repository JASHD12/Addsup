"""The referee's claim checker, written from docs/DESIGN.md alone (see referee/README.md)."""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from referee.fsds import Dataset, Num, Submission


@dataclass(frozen=True)
class MetricSpec:
    tags: tuple[str, ...]  # in order of preference; the first with a visible row wins
    unit: str  # USD, USD/shares or shares
    instant: bool  # balance-sheet item
    q4_derivable: bool  # fourth quarter = year minus nine months


# The one table of XBRL tags (us-gaap unless noted; dei for the cover-page share count).
METRICS: dict[str, MetricSpec] = {
    "revenue": MetricSpec(
        (
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "SalesRevenueNet",
            "RevenuesNetOfInterestExpense",
        ),
        "USD",
        False,
        True,
    ),
    "operating_income": MetricSpec(("OperatingIncomeLoss",), "USD", False, True),
    "net_income": MetricSpec(
        ("NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"),
        "USD",
        False,
        True,
    ),
    "eps_diluted": MetricSpec(
        ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"), "USD/shares", False, False
    ),
    "total_assets": MetricSpec(("Assets",), "USD", True, False),
    "total_liabilities": MetricSpec(("Liabilities",), "USD", True, False),
    "shareholders_equity": MetricSpec(
        (
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ),
        "USD",
        True,
        False,
    ),
    "operating_cash_flow": MetricSpec(
        (
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        ),
        "USD",
        False,
        True,
    ),
    "cash": MetricSpec(
        (
            "CashAndCashEquivalentsAtCarryingValue",
            "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
            "Cash",
        ),
        "USD",
        True,
        False,
    ),
    "shares_outstanding": MetricSpec(
        ("CommonStockSharesOutstanding", "EntityCommonStockSharesOutstanding"),
        "shares",
        True,
        False,
    ),
}
DEI_TAGS = frozenset({"EntityCommonStockSharesOutstanding"})
TAG_METRIC = {tag: m for m, spec in METRICS.items() for tag in spec.tags}
ALL_TAGS = frozenset(TAG_METRIC)
# Derived metrics: name -> (kind, numerator metric). Growth compares with the prior year.
DERIVED = {
    "revenue_growth": ("change_pct", "revenue"),
    "net_margin": ("ratio", "net_income"),
    "operating_margin": ("ratio", "operating_income"),
}
SCALES = {"one": Decimal(1), "thousand": Decimal(10) ** 3, "million": Decimal(10) ** 6}
SCALES["billion"] = Decimal(10) ** 9
KINDS = ("level", "change_pct", "ratio")
RATIO_BASES = ("operating_income", "net_income", "operating_cash_flow")  # a / revenue
BASES = ("first_reported", "restated")
RESTATEMENT = Decimal("0.005")
REL_TOL = Decimal("0.001")
PCT_TOL = Decimal("0.1")
NY = ZoneInfo("America/New_York")

Status = Literal["verified", "contradicted", "not_checkable"]


class NotCheckable(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Claim:
    id: str
    company: str
    metric: str
    period: str
    value: str
    unit: str
    scale: str
    kind: str
    basis: str | None = None

    @classmethod
    def from_json(cls, obj: Mapping[str, object]) -> Claim:
        def text(key: str) -> str:
            v = obj.get(key)
            if v is None or isinstance(v, bool | dict | list):
                raise ValueError(f"missing or invalid field {key!r}")
            return str(v)

        basis = obj.get("basis")
        return cls(
            id=text("id"),
            company=text("company"),
            metric=text("metric"),
            period=text("period"),
            value=text("value"),
            unit=text("unit"),
            scale=text("scale") if obj.get("scale") is not None else "one",
            kind=text("kind") if obj.get("kind") is not None else "level",
            basis=None if basis is None else str(basis),
        )


@dataclass(frozen=True)
class Verdict:
    id: str
    status: Status
    reason: str
    basis: str | None = None
    expected: Decimal | None = None
    adsh: str | None = None
    fact: str | None = None
    other_fact: dict[str, object] | None = None
    percent: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "status": self.status,
            "reason": self.reason,
            "basis": self.basis,
            "expected": _number(self.expected, self.percent),
            "adsh": self.adsh,
            "fact": self.fact,
            "other_fact": self.other_fact,
        }


def _number(d: Decimal | None, percent: bool = False) -> int | float | None:
    if d is None:
        return None
    if percent:
        return float(round(d, 6))
    return int(d) if d == d.to_integral_value() else float(d)


@dataclass(frozen=True, slots=True)
class Cand:
    """One value a claim can be compared with: a filed version, or a value derived from them."""

    value: Decimal
    basis: str  # first_reported, restated, only_version or mixed
    suspect: bool
    adsh: str
    fact: str
    split: bool = False


@dataclass(frozen=True, slots=True)
class Row:
    num: Num
    sub: Submission


# ---------------------------------------------------------------- periods


def parse_period(text: str) -> tuple[int, int | None]:
    m = re.fullmatch(r"\s*(?:Q([1-4])\s*)?FY\s*(\d{4})\s*", text, re.IGNORECASE)
    if m is None:
        m2 = re.fullmatch(r"\s*FY\s*(\d{4})\s*Q([1-4])\s*", text, re.IGNORECASE)
        if m2 is None:
            raise NotCheckable("bad_period")
        return int(m2.group(1)), int(m2.group(2))
    return int(m.group(2)), int(m.group(1)) if m.group(1) else None


def _nominal_year(d: date) -> int:
    """Calendar year a year end belongs to; 52/53-week ends in early January count back."""
    return (d - timedelta(days=14)).year


def _safe_date(y: int, m: int, d: int) -> date:
    try:
        return date(y, m, d)
    except ValueError:
        return date(y, m, 28)


def _near_fye(d: date, fye: tuple[int, int]) -> bool:
    return any(abs((d - _safe_date(y, *fye)).days) <= 14 for y in (d.year - 1, d.year, d.year + 1))


class Company:
    """The rows of one company, indexed by (tag, unit, end date, quarters)."""

    def __init__(self, cik: int, subs: Sequence[Submission], nums: Sequence[Num]) -> None:
        self.cik = cik
        by_adsh = {s.adsh: s for s in subs}
        self.rows: dict[tuple[str, str, date, int], list[Row]] = defaultdict(list)
        annual: Counter[date] = Counter()
        self.quarterly: set[date] = set()
        for n in nums:
            sub = by_adsh[n.adsh]
            end = n.ddate
            if n.taxonomy == "dei":  # cover-page count: dated after the period, keyed by it
                if sub.period is None or n.tag not in DEI_TAGS:
                    continue
                end = sub.period
            self.rows[(n.tag, n.uom, end, n.qtrs)].append(Row(n, sub))
            if n.qtrs == 4:
                annual[n.ddate] += 1
            elif n.qtrs in (1, 2, 3):
                self.quarterly.add(n.ddate)
        for rows in self.rows.values():
            rows.sort(key=lambda r: (r.sub.visible_from, r.sub.adsh))
        tenk = sorted((s for s in subs if s.annual), key=lambda s: s.visible_from)
        self.k_periods = {s.period for s in tenk if s.period is not None and s.fp == "FY"}
        self.q_periods = {s.period for s in subs if not s.annual and s.period is not None}
        annual.update(self.k_periods)
        self.quarterly |= self.q_periods
        self.annual = annual
        fye = next((s.fye for s in reversed(tenk) if s.fye), "")
        if not fye:
            fye = next((s.fye for s in sorted(subs, key=lambda s: s.visible_from) if s.fye), "1231")
        self.fye = (int(fye[:2]), int(fye[2:]))
        offsets = Counter(
            s.fy - _nominal_year(s.period)
            for s in tenk
            if s.fy is not None and s.period is not None and s.fp == "FY"
        )
        self.offset = offsets.most_common(1)[0][0] if offsets else 0

    def year_end(self, fy: int) -> tuple[date, bool]:
        """End of fiscal year ``fy`` as the company names it; bool: found in the data."""
        target = fy - self.offset
        found = [d for d in self.annual if _nominal_year(d) == target and _near_fye(d, self.fye)]
        if found:
            return max(found, key=lambda d: (d in self.k_periods, self.annual[d], d)), True
        for y in (target, target + 1):
            guess = _safe_date(y, *self.fye)
            if _nominal_year(guess) == target:
                return guess, False
        return _safe_date(target, *self.fye), False

    def quarter_end(self, fy: int, q: int) -> tuple[date, bool]:
        if q == 4:
            return self.year_end(fy)
        prev, cur = self.year_end(fy - 1)[0], self.year_end(fy)[0]
        step = (cur - prev).days / 4 if 300 < (cur - prev).days < 400 else 91.0
        target = prev + timedelta(days=round(q * step))
        near = [d for d in self.quarterly if abs((d - target).days) <= 15]
        if near:
            return min(near, key=lambda d: (abs((d - target).days), d not in self.q_periods)), True
        return target, False


# ---------------------------------------------------------------- versions


def _agree(a: Decimal, b: Decimal) -> bool:
    if a == b:
        return True
    return a != 0 and abs(a - b) / abs(a) <= RESTATEMENT


def _factor_off(a: Decimal, b: Decimal) -> bool:
    """Differs by a factor of 1,000 or 1,000,000, or only in sign."""
    if a != 0 and a == -b:
        return True
    return any(_agree(a, b * k) or _agree(b, a * k) for k in (Decimal(1000), Decimal(1000000)))


def _split(a: Decimal, b: Decimal) -> bool:
    """A near-whole factor of at least 2 (rounding of per-share values allowed for)."""
    if a == 0 or b == 0:
        return False
    big, small = max(abs(a), abs(b)), min(abs(a), abs(b))
    n = round(big / small)
    return n >= 2 and abs(big / n - small) <= Decimal("0.005") + Decimal("0.02") * small


def label_versions(rows: Sequence[Row], per_share: bool) -> list[Cand]:
    """Versions in order of acceptance, one per filing, with basis labels and suspect flags."""
    vs = list({r.sub.adsh: r for r in reversed(rows)}.values())[::-1]  # first row per filing
    values = [r.num.value for r in vs]
    first = values[0]
    restated = [not _agree(first, v) for v in values]

    def support(x: Decimal) -> int:
        return sum(_agree(x, w) for w in values)

    out = []
    for r, v, changed in zip(vs, values, restated, strict=True):
        basis = ("restated" if changed else "first_reported") if any(restated) else "only_version"
        suspect = any(_factor_off(v, w) and support(v) <= support(w) for w in values)
        n = r.num
        fact = (
            f"{n.taxonomy}:{n.tag} {n.uom} end={n.ddate} qtrs={n.qtrs} filed={r.sub.visible_from}"
        )
        split = per_share and changed and not suspect and _split(first, v)
        out.append(Cand(v, basis, suspect, r.sub.adsh, fact, split))
    return out


def _rep(cands: Sequence[Cand], basis: str, last: bool) -> list[Cand]:
    group = [c for c in cands if c.basis == basis]
    clean = [c for c in group if not c.suspect] or group
    return [] if not clean else [clean[-1] if last else clean[0]]


def _join(a: str, b: str) -> str:
    if "mixed" in (a, b):
        return "mixed"
    if a == b or b == "only_version":
        return a
    return b if a == "only_version" else "mixed"


def combine(
    a: Sequence[Cand],
    b: Sequence[Cand],
    fn: Callable[[Decimal, Decimal], Decimal | None],
    op: str,
) -> list[Cand]:
    """Every pairing of the operands' first-reported and latest values, labelled by basis."""

    def reps(c: Sequence[Cand]) -> list[Cand]:
        mixed = [x for x in c if x.basis == "mixed"]
        return (
            _rep(c, "first_reported", False)
            + _rep(c, "only_version", True)
            + _rep(c, "restated", True)
            + mixed
        )

    out = []
    for x, y in itertools.product(reps(a), reps(b)):
        v = fn(x.value, y.value)
        if v is not None:
            fact = f"({x.fact}) {op} ({y.fact})"
            out.append(Cand(v, _join(x.basis, y.basis), x.suspect or y.suspect, x.adsh, fact))
    return out


def pick(cands: Sequence[Cand], basis: str | None) -> Cand | None:
    """The value a claim is held to: on its basis, else the latest consistent one."""
    ok = [c for c in cands if c.basis != "mixed" and not c.suspect]
    if basis == "first_reported":
        ok = [c for c in ok if c.basis in ("first_reported", "only_version")]
        return ok[0] if ok else None
    if basis == "restated":
        ok = [c for c in ok if c.basis in ("restated", "only_version")]
    return ok[-1] if ok else None


def decide(
    cands: Sequence[Cand], basis: str | None, close: Callable[[Decimal], bool]
) -> tuple[Status, str, Cand | None]:
    consistent = [c for c in cands if c.basis != "mixed"]
    allowed = [c for c in consistent if basis is None or c.basis in (basis, "only_version")]
    hits = [c for c in allowed if close(c.value)]
    if hits:
        return "verified", "match", hits[-1]
    expected = pick(cands, basis)
    if expected is None:
        return "not_checkable", "suspect_fact", None
    if any(close(c.value) for c in consistent):
        return "contradicted", "wrong_basis", expected
    if any(close(c.value) for c in cands if c.basis == "mixed"):
        return "contradicted", "mixed_basis", expected
    return "contradicted", "value_mismatch", expected


# ---------------------------------------------------------------- the checker


def parse_value(text: str) -> tuple[Decimal, Decimal]:
    """The written number and half a unit of its last written digit."""
    t = text.strip().replace(",", "").replace("$", "").replace("%", "").replace("\u2212", "-")
    neg = t.startswith("(") and t.endswith(")")
    try:
        x = Decimal(t.strip("()").strip())
    except InvalidOperation:
        raise NotCheckable("bad_claim") from None
    exp = x.as_tuple().exponent
    if not x.is_finite() or not isinstance(exp, int):
        raise NotCheckable("bad_claim")
    return (-x if neg else x), Decimal(5).scaleb(exp - 1)


def parse_as_of(text: str) -> datetime:
    """A date means the end of that day; times are New York local unless an offset is given."""
    text = text.strip()
    if len(text) == 10:
        return datetime.combine(date.fromisoformat(text), time.max)
    dt = datetime.fromisoformat(text)
    return dt.astimezone(NY).replace(tzinfo=None) if dt.tzinfo else dt


def load_tickers(path: Path) -> dict[str, int]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, int] = {}
    for key, val in raw.items():
        if isinstance(val, dict):  # SEC company_tickers.json shape
            out[str(val["ticker"]).upper()] = int(val["cik_str"])
        else:
            out[str(key).upper()] = int(val)
    return out


class Referee:
    def __init__(self, data: Dataset, tickers: Mapping[str, int] | None = None) -> None:
        self.tickers = {k.upper(): v for k, v in (tickers or {}).items()}
        subs: dict[int, list[Submission]] = defaultdict(list)
        nums: dict[int, list[Num]] = defaultdict(list)
        for s in data.subs.values():
            subs[s.cik].append(s)
        for n in data.nums:
            nums[data.subs[n.adsh].cik].append(n)
        self.companies = {cik: Company(cik, ss, nums[cik]) for cik, ss in subs.items()}

    def company(self, text: str) -> Company:
        t = text.strip().upper()
        t = t[3:].strip() if t.startswith("CIK") else t
        cik = int(t) if t.isdigit() else self.tickers.get(t)
        if cik is None or cik not in self.companies:
            raise NotCheckable("unknown_company")
        return self.companies[cik]

    def _versions(
        self, co: Company, metric: str, key: tuple[date, int, bool], as_of: datetime
    ) -> list[Cand]:
        spec = METRICS[metric]
        end, qtrs, _exact = key
        for tag in spec.tags:
            vis = [
                r
                for r in co.rows.get((tag, spec.unit, end, qtrs), [])
                if r.sub.visible_from <= as_of
            ]
            if vis:
                return label_versions(vis, spec.unit != "USD")
        later = any(co.rows.get((tag, spec.unit, end, qtrs)) for tag in spec.tags)
        raise NotCheckable("not_yet_filed" if later or end > as_of.date() else "no_fact")

    def operand(
        self, co: Company, metric: str, fy: int, q: int | None, as_of: datetime
    ) -> list[Cand]:
        spec = METRICS[metric]
        end, exact = co.year_end(fy) if q is None else co.quarter_end(fy, q)
        qtrs = 0 if spec.instant else (4 if q is None else 1)
        try:
            return self._versions(co, metric, (end, qtrs, exact), as_of)
        except NotCheckable:
            if q != 4 or not spec.q4_derivable:
                raise
        year = self._versions(co, metric, (end, 4, exact), as_of)
        end9, exact9 = co.quarter_end(fy, 3)
        try:
            nine = self._versions(co, metric, (end9, 3, exact9), as_of)
        except NotCheckable:
            raise NotCheckable("no_fact") from None
        return combine(year, nine, lambda a, b: a - b, "minus")

    def check(self, claim: Claim, as_of: datetime) -> Verdict:
        try:
            return self._check(claim, as_of)
        except NotCheckable as e:
            return Verdict(claim.id, "not_checkable", e.reason)

    def _check(self, claim: Claim, as_of: datetime) -> Verdict:
        if claim.metric in DERIVED:
            kind, base = DERIVED[claim.metric]
            if claim.kind != kind:
                raise NotCheckable("unit_mismatch")
        elif claim.metric in METRICS:
            kind, base = claim.kind, claim.metric
        else:
            raise NotCheckable("unknown_metric")
        if kind not in KINDS or claim.scale not in SCALES or claim.basis not in (None, *BASES):
            raise NotCheckable("bad_claim")
        fy, q = parse_period(claim.period)
        percent = kind != "level"
        if percent and (claim.unit != "percent" or claim.scale != "one"):
            raise NotCheckable("unit_mismatch")
        if kind == "level" and claim.unit != METRICS[base].unit:
            raise NotCheckable("unit_mismatch")
        if kind == "ratio" and base not in RATIO_BASES:
            raise NotCheckable("unit_mismatch")
        x, half = parse_value(claim.value)
        co = self.company(claim.company)

        if kind == "level":
            cands = self.operand(co, base, fy, q, as_of)
            s = SCALES[claim.scale]

            def close(f: Decimal) -> bool:
                return abs(x * s - f) <= half * s + REL_TOL * abs(f)
        else:
            cands = self._derived(co, kind, base, fy, q, as_of)
            tol = max(PCT_TOL, half)

            def close(f: Decimal) -> bool:
                return abs(x - f) <= tol

        status, reason, c = decide(cands, claim.basis, close)
        if c is None:
            return Verdict(claim.id, status, reason)
        other = None
        if reason == "value_mismatch" and kind == "level":
            other = self.other_fact(co, claim, base, fy, q, x, half, as_of)
            reason = "value_of_other_fact" if other else reason
        fact = c.fact + (" [split-adjusted]" if c.split else "")
        return Verdict(claim.id, status, reason, c.basis, c.value, c.adsh, fact, other, percent)

    def _derived(
        self, co: Company, kind: str, base: str, fy: int, q: int | None, as_of: datetime
    ) -> list[Cand]:
        try:
            a = self.operand(co, base, fy, q, as_of)
        except NotCheckable as e:
            own = "not_yet_filed" if e.reason == "not_yet_filed" else "operand_missing"
            raise NotCheckable(own) from None
        try:
            if kind == "change_pct":
                b = self.operand(co, base, fy - 1, q, as_of)
            else:
                b = self.operand(co, "revenue", fy, q, as_of)
        except NotCheckable as e:
            own_period = kind == "ratio" and e.reason == "not_yet_filed"
            raise NotCheckable("not_yet_filed" if own_period else "operand_missing") from None

        def growth(p: Decimal, r: Decimal) -> Decimal | None:
            return None if r == 0 else (p - r) / abs(r) * 100

        def margin(p: Decimal, r: Decimal) -> Decimal | None:
            return None if r == 0 else p / r * 100

        cands = combine(a, b, growth if kind == "change_pct" else margin, kind)
        if not cands:
            raise NotCheckable("operand_missing")
        return cands

    def other_fact(
        self,
        co: Company,
        claim: Claim,
        metric: str,
        fy: int,
        q: int | None,
        x: Decimal,
        half: Decimal,
        as_of: datetime,
    ) -> dict[str, object] | None:
        """Another visible fact of the ten metrics that the written number matches."""
        spec = METRICS[metric]
        end = (co.year_end(fy) if q is None else co.quarter_end(fy, q))[0]
        own = (end, 0 if spec.instant else (4 if q is None else 1))
        s0 = SCALES[claim.scale]
        scales = [(claim.scale, s0)] + [(k, v) for k, v in SCALES.items() if k != claim.scale]
        if spec.unit == "USD/shares":
            scales = scales[:1]
        for name, s in scales:
            for (tag, uom, d, qtrs), rows in co.rows.items():
                other_metric = TAG_METRIC[tag]
                if uom != spec.unit or (other_metric == metric and (d, qtrs) == own and s == s0):
                    continue
                for r in rows:
                    f = r.num.value
                    visible = r.sub.visible_from <= as_of and f != 0
                    if visible and abs(x * s - f) <= half * s + REL_TOL * abs(f):
                        return {
                            "metric": other_metric,
                            "tag": tag,
                            "end": d.isoformat(),
                            "qtrs": qtrs,
                            "value": _number(f),
                            "scale": name,
                            "adsh": r.sub.adsh,
                        }
        return None


def check_record(ref: Referee, obj: object, as_of: datetime) -> Verdict:
    """Check one decoded JSON line; malformed lines give ``not_checkable``/``bad_claim``."""
    if not isinstance(obj, dict):
        return Verdict("", "not_checkable", "bad_claim")
    try:
        claim = Claim.from_json(obj)
    except ValueError:
        return Verdict(str(obj.get("id", "")), "not_checkable", "bad_claim")
    return ref.check(claim, as_of)
