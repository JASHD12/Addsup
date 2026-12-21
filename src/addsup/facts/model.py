"""Data models of the facts layer.

Every fact carries its tag, period, form, accession number, filing date and acceptance time
(rule 3). Nothing accepted after an as-of time is visible to any code path; the single place
that decides visibility is :meth:`FactRow.visible_at`.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from enum import StrEnum
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict

EASTERN = ZoneInfo("America/New_York")


class PeriodKind(StrEnum):
    INSTANT = "instant"
    DURATION = "duration"


class FactRow(BaseModel):
    """One row of an SEC company-facts file, joined with its filing's acceptance time."""

    model_config = ConfigDict(frozen=True)

    cik: int
    taxonomy: str
    tag: str
    unit: str
    start: date | None
    end: date
    val: Decimal
    accn: str
    fy: int | None
    fp: str | None
    form: str
    filed: date
    frame: str | None = None
    accepted: datetime | None = None
    accepted_source: str | None = None  # "sgml_header", "imputed" or None (no filing found)

    @property
    def period_kind(self) -> PeriodKind:
        return PeriodKind.INSTANT if self.start is None else PeriodKind.DURATION

    @property
    def days(self) -> int:
        """Length of a duration in days (end - start + 1); 0 for an instant."""
        if self.start is None:
            return 0
        return (self.end - self.start).days + 1

    @property
    def visible_at(self) -> datetime:
        """The first moment at which this row is public, in UTC.

        The acceptance time when known. Without it, the end of the filing day in New York,
        which is never earlier than the true acceptance time (conservative for as-of).
        """
        if self.accepted is not None:
            return self.accepted
        return end_of_filing_day(self.filed)

    def visible(self, as_of: datetime | None) -> bool:
        return as_of is None or self.visible_at <= as_of

    @property
    def period_key(self) -> tuple[date | None, date]:
        return (self.start, self.end)

    @property
    def filing_url(self) -> str:
        nodash = self.accn.replace("-", "")
        return f"https://www.sec.gov/Archives/edgar/data/{self.cik}/{nodash}/{self.accn}-index.htm"


class Filing(BaseModel):
    """Metadata of one filing from the submissions file (or its header).

    ``accepted`` is the time used for the as-of rule. From a filing header it is exact
    (``accepted_source="sgml_header"``). Without a header it is imputed as `edgar-pit` does:
    the later of the end of the filing day in New York and the submissions file's time plus
    six hours (that time is kept in ``accepted_api`` for diagnostics only).
    """

    model_config = ConfigDict(frozen=True)

    cik: int
    accn: str
    form: str
    filed: date
    accepted: datetime | None
    accepted_api: datetime | None = None
    accepted_source: str = "imputed"
    report_date: date | None = None


def end_of_filing_day(filed: date) -> datetime:
    return datetime.combine(filed, time(23, 59, 59), tzinfo=EASTERN).astimezone(UTC)


def impute_acceptance(filed: date, api: datetime | None) -> datetime:
    eod = end_of_filing_day(filed)
    if api is None:
        return eod
    return max(eod, api + timedelta(hours=6))


def ensure_utc(moment: datetime) -> datetime:
    """Naive datetimes are refused: an as-of time without a zone is a bug waiting to leak."""
    if moment.tzinfo is None:
        raise ValueError("as-of times must carry a time zone")
    return moment.astimezone(UTC)


def parse_as_of(text: str) -> datetime:
    """Parse an as-of time. A bare date means the end of that day in New York."""
    text = text.strip()
    if len(text) == 10:
        day = date.fromisoformat(text)
        return datetime.combine(day, time(23, 59, 59), tzinfo=EASTERN).astimezone(UTC)
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return ensure_utc(moment)


def one_second_before(moment: datetime) -> datetime:
    return moment - timedelta(seconds=1)
