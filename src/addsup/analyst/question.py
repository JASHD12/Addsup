"""Questions the arms answer, and the figures each question requires.

Four templates as in the design (``docs/DESIGN.md``, Study 1): last year's key figures; a
two-year comparison with growth and margins; balance sheet and cash generation; restated
history (only for companies with a restated or split-adjusted figure in the window). The
harder set (floor rule) asks for quarters, including a fourth quarter the company never
reports on its own.
"""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from addsup.facts.periods import parse_period

Template = Literal["key_figures", "two_year", "balance_cash", "restated_history", "harder"]


class Required(BaseModel):
    model_config = ConfigDict(frozen=True)

    metric: str
    period: str
    basis: Literal["first_reported", "restated"] | None = None


class Question(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    company: str
    template: Template
    period: str
    as_of: str = Field(description="ISO time or date; nothing filed later is visible")
    required: list[Required]
    split: Literal["dev", "test"] = "dev"

    def text(self) -> str:
        return TEMPLATES[self.template].format(company=self.company, period=self.period)

    def task_block(self) -> str:
        """The structured part every arm passes on, so that answers can be scored."""
        return json.dumps(
            {
                "question_id": self.id,
                "company": self.company,
                "period": self.period,
                "as_of": self.as_of,
                "required": [r.model_dump(exclude_none=True) for r in self.required],
            },
            indent=1,
        )


TEMPLATES: dict[str, str] = {
    "key_figures": (
        "Write a short factual summary of {company}'s results for {period}: revenue, "
        "operating income, net income and diluted earnings per share."
    ),
    "two_year": (
        "Compare {company}'s {period} with the year before: revenue in both years, revenue "
        "growth, net margin and operating margin."
    ),
    "balance_cash": (
        "Describe {company}'s balance sheet at the end of {period} and its cash generation in "
        "that year: total assets, total liabilities, shareholders' equity, cash, operating "
        "cash flow and shares outstanding."
    ),
    "restated_history": (
        "For {company}, give the figures of {period} as first reported and as they stand now, "
        "and say which changed and why it matters for comparisons."
    ),
    "harder": (
        "Give {company}'s revenue, operating income and net income for each quarter of "
        "{period}, including the fourth quarter, and the full-year operating margin."
    ),
}


def required_for(
    template: Template, period: str, restated: list[str] | None = None
) -> list[Required]:
    spec = parse_period(period)
    p = spec.label
    prior = spec.prior().label
    if template == "key_figures":
        names = ["revenue", "operating_income", "net_income", "eps_diluted"]
        return [Required(metric=m, period=p) for m in names]
    if template == "two_year":
        return [
            Required(metric="revenue", period=p),
            Required(metric="revenue", period=prior),
            Required(metric="revenue_growth", period=p),
            Required(metric="net_margin", period=p),
            Required(metric="operating_margin", period=p),
        ]
    if template == "balance_cash":
        names = [
            "total_assets",
            "total_liabilities",
            "shareholders_equity",
            "cash",
            "operating_cash_flow",
            "shares_outstanding",
        ]
        return [Required(metric=m, period=p) for m in names]
    if template == "restated_history":
        out: list[Required] = []
        for m in restated or ["revenue"]:
            out.append(Required(metric=m, period=p, basis="first_reported"))
            out.append(Required(metric=m, period=p, basis="restated"))
        return out
    out = []
    for q in (1, 2, 3, 4):
        for m in ("revenue", "operating_income", "net_income"):
            out.append(Required(metric=m, period=f"Q{q} FY{spec.fy}"))
    out.append(Required(metric="operating_margin", period=p))
    return out


def make_question(
    qid: str,
    company: str,
    template: Template,
    period: str,
    as_of: str,
    split: Literal["dev", "test"] = "dev",
    restated: list[str] | None = None,
) -> Question:
    return Question(
        id=qid,
        company=company,
        template=template,
        period=parse_period(period).label,
        as_of=as_of,
        required=required_for(template, period, restated),
        split=split,
    )


def demo_questions() -> list[Question]:
    """Questions on the invented demo companies, for dry runs and tests only."""
    return [
        make_question("demo-exmp-key", "EXMP", "key_figures", "FY2024", "2025-06-30"),
        make_question("demo-exmp-two", "EXMP", "two_year", "FY2024", "2025-06-30"),
        make_question("demo-smpl-bal", "SMPL", "balance_cash", "FY2024", "2025-06-30"),
        make_question(
            "demo-exmp-restated",
            "EXMP",
            "restated_history",
            "FY2024",
            "2025-06-30",
            restated=["eps_diluted"],
        ),
        make_question("demo-janr-key", "JANR", "key_figures", "FY2024", "2025-06-30"),
    ]
