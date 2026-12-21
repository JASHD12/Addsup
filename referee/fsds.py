"""Loader for the SEC Financial Statement Data Sets (one folder or zip per quarter).

Reads ``sub.txt`` and ``num.txt`` (tab separated, header row) into small dataclasses.
Only rows of the parent entity without dimensions (empty ``segments`` and ``coreg``) and
with a standard taxonomy (``us-gaap/...`` or ``dei/...``) are kept.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path

#: Forms the referee reads: annual and quarterly reports, their amendments and transitions.
FORMS = frozenset({"10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "10-KT/A", "10-QT", "10-QT/A"})
TAXONOMIES = frozenset({"us-gaap", "dei"})


@dataclass(frozen=True, slots=True)
class Submission:
    adsh: str
    cik: int
    name: str
    form: str
    period: date | None
    fye: str
    fy: int | None
    fp: str
    filed: date | None
    accepted: datetime | None
    prevrpt: bool

    @property
    def visible_from(self) -> datetime:
        """New York local time from which the filing is public (acceptance time)."""
        if self.accepted is not None:
            return self.accepted
        if self.filed is not None:
            return datetime.combine(self.filed, time.max)
        return datetime.max

    @property
    def annual(self) -> bool:
        return self.form.startswith("10-K")


@dataclass(frozen=True, slots=True)
class Num:
    adsh: str
    tag: str
    taxonomy: str
    ddate: date
    qtrs: int
    uom: str
    value: Decimal


@dataclass
class Dataset:
    subs: dict[str, Submission] = field(default_factory=dict)
    nums: list[Num] = field(default_factory=list)


def norm_uom(uom: str) -> str:
    """Normalise unit spellings: ``USD/shares``, ``USD``, ``shares``, ``pure``."""
    u = uom.strip().replace(" ", "").lower()
    if u in {"usd/shares", "usd/share", "usdpershare", "usd/sh"}:
        return "USD/shares"
    return {"usd": "USD", "shares": "shares", "share": "shares", "pure": "pure"}.get(u, uom)


def _date(text: str) -> date | None:
    text = text.strip()
    if len(text) != 8 or not text.isdigit():
        return None
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:]))
    except ValueError:
        return None


def _accepted(text: str) -> datetime | None:
    try:
        return datetime.strptime(text.strip()[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _int(text: str) -> int | None:
    text = text.strip()
    try:
        return int(float(text)) if text else None
    except ValueError:
        return None


def quarter_sources(path: Path) -> list[Path]:
    """A quarter folder, a quarter zip, or a folder holding several of them."""
    if path.is_file():
        return [path]
    if (path / "sub.txt").is_file():
        return [path]
    found = [p for p in sorted(path.iterdir()) if (p / "sub.txt").is_file()]
    found += [p for p in sorted(path.iterdir()) if p.suffix.lower() == ".zip" and p.is_file()]
    if not found:
        raise FileNotFoundError(f"no sub.txt/num.txt quarter found under {path}")
    return found


@contextmanager
def _open(source: Path, name: str) -> Iterator[Iterable[str]]:
    if source.is_file():
        with zipfile.ZipFile(source) as zf:
            member = next(n for n in zf.namelist() if n.rsplit("/", 1)[-1] == name)
            with zf.open(member) as raw:
                yield io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
    else:
        with (source / name).open(encoding="utf-8", errors="replace", newline="") as fh:
            yield fh


def _table(lines: Iterable[str]) -> Iterator[tuple[dict[str, int], list[str]]]:
    it = iter(lines)
    header = next(it, "").rstrip("\r\n").split("\t")
    cols = {h.strip().lower(): i for i, h in enumerate(header)}
    width = len(header)
    for line in it:
        parts = line.rstrip("\r\n").split("\t")
        if len(parts) < width:
            parts += [""] * (width - len(parts))
        yield cols, parts


def _read_subs(source: Path, forms: Collection[str], out: dict[str, Submission]) -> None:
    with _open(source, "sub.txt") as lines:
        for c, f in _table(lines):
            form = f[c["form"]].strip()
            cik = _int(f[c["cik"]])
            if form not in forms or cik is None:
                continue

            def get(col: str, f: list[str] = f, c: dict[str, int] = c) -> str:
                return f[c[col]].strip() if col in c else ""

            adsh = get("adsh")
            out[adsh] = Submission(
                adsh=adsh,
                cik=cik,
                name=get("name"),
                form=form,
                period=_date(get("period")),
                fye=get("fye").zfill(4) if get("fye") else "",
                fy=_int(get("fy")),
                fp=get("fp").upper(),
                filed=_date(get("filed")),
                accepted=_accepted(get("accepted")),
                prevrpt=get("prevrpt") == "1",
            )


def _read_nums(
    source: Path, subs: dict[str, Submission], tags: Collection[str] | None, out: list[Num]
) -> None:
    with _open(source, "num.txt") as lines:
        for c, f in _table(lines):
            if "segments" in c and f[c["segments"]].strip():
                continue
            if "coreg" in c and f[c["coreg"]].strip():
                continue
            tag = f[c["tag"]].strip()
            adsh = f[c["adsh"]].strip()
            if (tags is not None and tag not in tags) or adsh not in subs:
                continue
            taxonomy = f[c["version"]].split("/", 1)[0].strip()
            ddate, qtrs = _date(f[c["ddate"]]), _int(f[c["qtrs"]])
            raw = f[c["value"]].strip()
            if taxonomy not in TAXONOMIES or ddate is None or qtrs is None or not raw:
                continue
            try:
                value = Decimal(raw)
            except InvalidOperation:
                continue
            out.append(Num(adsh, tag, taxonomy, ddate, qtrs, norm_uom(f[c["uom"]]), value))


def load(
    paths: Iterable[Path],
    tags: Collection[str] | None = None,
    forms: Collection[str] = FORMS,
) -> Dataset:
    """Load quarter folders or zips; ``tags`` restricts ``num.txt`` rows to keep memory low."""
    data = Dataset()
    sources = [s for p in paths for s in quarter_sources(Path(p))]
    for source in sources:
        _read_subs(source, forms, data.subs)
    for source in sources:
        _read_nums(source, data.subs, tags, data.nums)
    return data
