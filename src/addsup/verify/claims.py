"""Claim and Verdict models and their JSON schema (T103).

A claim is one number in a text, bound to company, metric, period, unit and scale. A
verdict says whether the filed facts verify or contradict it, or why it cannot be checked,
and names the fact used, its accession number and its basis.
"""

from __future__ import annotations

import json
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Kind(StrEnum):
    LEVEL = "level"
    CHANGE_PCT = "change_pct"
    RATIO = "ratio"


class Scale(StrEnum):
    ONE = "one"
    THOUSAND = "thousand"
    MILLION = "million"
    BILLION = "billion"

    @property
    def factor(self) -> Decimal:
        return {
            Scale.ONE: Decimal(1),
            Scale.THOUSAND: Decimal(1_000),
            Scale.MILLION: Decimal(1_000_000),
            Scale.BILLION: Decimal(1_000_000_000),
        }[self]


class ClaimUnit(StrEnum):
    USD = "USD"
    USD_PER_SHARE = "USD/shares"
    SHARES = "shares"
    PERCENT = "percent"
    OTHER = "other"


class BasisRequest(StrEnum):
    FIRST_REPORTED = "first_reported"
    RESTATED = "restated"


class Span(BaseModel):
    model_config = ConfigDict(frozen=True)
    start: int
    end: int
    text: str


class Claim(BaseModel):
    """One number in a text, bound to what it is meant to state."""

    model_config = ConfigDict(frozen=True)

    company: str = Field(description="Ticker or CIK of the company")
    metric: str = Field(description="One of the ten metrics or three derived values")
    period: str = Field(description="Fiscal period, e.g. FY2024 or Q3 FY2024")
    value: Decimal = Field(description="The number as written, before scale")
    value_text: str | None = Field(
        default=None,
        description="The number exactly as written (digits only part), to know its precision",
    )
    unit: ClaimUnit = ClaimUnit.USD
    scale: Scale = Scale.ONE
    kind: Kind = Kind.LEVEL
    basis: BasisRequest | None = Field(
        default=None, description="Set when the text or the question fixes the basis"
    )
    compare_period: str | None = Field(
        default=None, description="For growth: the earlier period, if not the year before"
    )
    span: Span | None = None

    @property
    def written(self) -> str:
        return self.value_text if self.value_text is not None else format(self.value, "f")

    @property
    def absolute(self) -> Decimal:
        return self.value * self.scale.factor


class Status(StrEnum):
    VERIFIED = "verified"
    CONTRADICTED = "contradicted"
    NOT_CHECKABLE = "not_checkable"


class Reason(StrEnum):
    # verified
    MATCH = "match"
    # contradicted
    VALUE_MISMATCH = "value_mismatch"
    WRONG_BASIS = "wrong_basis"
    MIXED_BASIS = "mixed_basis"
    VALUE_OF_OTHER_FACT = "value_of_other_fact"
    # not checkable
    UNKNOWN_COMPANY = "unknown_company"
    UNKNOWN_METRIC = "unknown_metric"
    BAD_PERIOD = "bad_period"
    NOT_YET_FILED = "not_yet_filed"
    NO_FACT = "no_fact"
    OPERAND_MISSING = "operand_missing"
    SUSPECT_FACT = "suspect_fact"
    UNIT_MISMATCH = "unit_mismatch"
    UNSUPPORTED = "unsupported"
    UNBOUND = "unbound"


class FactRef(BaseModel):
    """The filed fact a verdict rests on."""

    model_config = ConfigDict(frozen=True)

    cik: int
    tag: str
    unit: str
    start: str | None
    end: str
    value: Decimal
    accn: str
    form: str
    filed: str
    accepted: str | None
    url: str
    metric: str | None = None
    period: str | None = None
    basis: str | None = None


class Verdict(BaseModel):
    model_config = ConfigDict(frozen=True)

    claim: Claim
    status: Status
    reason: Reason
    basis: str | None = None
    fact: FactRef | None = None
    operands: list[FactRef] = Field(default_factory=list)
    expected: Decimal | None = Field(default=None, description="The value the facts give")
    tolerance: Decimal | None = None
    other_fact: FactRef | None = Field(
        default=None, description="For value_of_other_fact: the fact whose value was written"
    )
    note: str | None = None


def schemas() -> dict[str, Any]:
    return {
        "Claim": Claim.model_json_schema(),
        "Verdict": Verdict.model_json_schema(),
    }


def schema_json() -> str:
    return json.dumps(schemas(), indent=2, sort_keys=True)
