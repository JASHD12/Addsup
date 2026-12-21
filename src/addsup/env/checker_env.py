"""The checker behind TRL's `environment_factory` contract (T413).

TRL 1.20 creates one environment per rollout, calls ``reset(**row)`` with the data set row,
exposes every public method other than ``reset`` and ``get_reward`` as a tool (name, type
hints and Google-style docstring), and calls ``get_reward()`` once the rollout ends.

The model looks facts up with the tools and hands its answer in with ``submit_answer``.
Reward (docs/DESIGN.md, Interfaces):

    (verified - contradicted) / max(stated, required), and 0 if a required figure is missing.

Nothing accepted after the row's as-of time is visible to any tool. Rule 11: an
environment refuses rows about the study companies, so they cannot reach training data.
No training happens here.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from addsup.analyst.answer import FORMAT_RULES, AnswerError, parse_answer
from addsup.analyst.arms.base import ArmResult
from addsup.analyst.question import Question, Required
from addsup.analyst.score import Score, score
from addsup.analyst.tools import Tools
from addsup.facts.model import parse_as_of
from addsup.service import Service


class StudyCompanyError(ValueError):
    """A row names a study company (rule 11)."""


def reward(s: Score) -> float:
    """(verified - contradicted) / max(stated, required); 0 if a required figure is missing."""
    if s.required and s.required_stated < s.required:
        return 0.0
    denom = max(s.stated, s.required)
    if denom == 0:
        return 0.0
    return (s.verified - s.contradicted) / denom


class CheckerEnv:
    """One rollout: a question about one company, the fact tools, and the checker's reward."""

    def __init__(
        self,
        service: Service | None = None,
        snapshot: str = "demo",
        forbidden_ciks: Iterable[int] = (),
        max_tool_calls: int = 30,
    ) -> None:
        self._service = service or Service.load(snapshot)
        self._forbidden = frozenset(int(c) for c in forbidden_ciks)
        self._max_calls = max_tool_calls
        self._question: Question | None = None
        self._tools: Tools | None = None
        self._answer_text: str | None = None
        self._calls = 0
        self._last: Score | None = None

    # -- contract -----------------------------------------------------------------

    def reset(self, **row: Any) -> str:
        """Start a rollout from a data set row: company, period, as_of, required, and
        optionally id and template. Returns the text appended to the prompt."""
        q = _question(row)
        c = self._service.companies.resolve(q.company)
        if c is None:
            raise LookupError(f"unknown company: {q.company}")
        if c.cik in self._forbidden:
            raise StudyCompanyError(f"{c.ticker} is a study company and cannot be trained on")
        self._question = q
        self._tools = Tools(self._service, parse_as_of(q.as_of))
        self._answer_text = None
        self._calls = 0
        self._last = None
        return (
            f"Company {c.ticker}, period {q.period}, facts as filed by {q.as_of}.\n"
            f"Look figures up with the tools, then call submit_answer.\n{FORMAT_RULES}"
        )

    def get_reward(self) -> float:
        """Score the submitted answer with the checker."""
        return reward(self.result)

    # -- tools (public methods are tools) -----------------------------------------

    def get_facts(self, company: str, metric: str, period: str = "") -> str:
        """Every filed version of one metric of a company, as filed by the as-of time.

        Args:
            company: Ticker or CIK.
            metric: One of revenue, operating_income, net_income, eps_diluted,
                total_assets, total_liabilities, shareholders_equity,
                operating_cash_flow, cash, shares_outstanding.
            period: A fiscal period such as FY2024, or empty for all periods.

        Returns:
            JSON with one row per filed value: value, unit, period, form, accession
            number, filing date and basis.
        """
        return self._call("get_facts", company=company, metric=metric, period=period or None)

    def list_filings(self, company: str) -> str:
        """The filings of a company visible at the as-of time.

        Args:
            company: Ticker or CIK.

        Returns:
            JSON list of filings with accession number, form and dates.
        """
        return self._call("list_filings", company=company)

    def calc(self, expression: str) -> str:
        """Exact decimal arithmetic with + - * / and parentheses.

        Args:
            expression: For example "(27.2 - 21.45) / 21.45 * 100".

        Returns:
            JSON with the result.
        """
        return self._call("calc", expression=expression)

    def submit_answer(self, answer: str) -> str:
        """Hand in the final answer. Call it once, at the end.

        Args:
            answer: One JSON object {"prose": ..., "figures": [...]} as in the format rules.

        Returns:
            Whether the answer could be read. The checker scores it after the rollout.
        """
        if self._question is None:
            return json.dumps({"error": "call reset first"})
        try:
            parsed = parse_answer(answer)
        except AnswerError as e:
            self._answer_text = None
            return json.dumps({"accepted": False, "error": str(e)})
        self._answer_text = answer
        return json.dumps({"accepted": True, "figures": len(parsed.figures)})

    # -- helpers (private, so not tools) ------------------------------------------

    def _call(self, name: str, **arguments: Any) -> str:
        from addsup.analyst.gateway import ToolCall

        if self._tools is None:
            return json.dumps({"error": "call reset first"})
        self._calls += 1
        if self._calls > self._max_calls:
            return json.dumps({"error": f"tool call limit {self._max_calls} reached"})
        args = {k: v for k, v in arguments.items() if v is not None}
        return self._tools.call(ToolCall(id=f"c{self._calls}", name=name, arguments=args))

    @property
    def result(self) -> Score:
        """The checker's score of the submitted answer. A property, so not a tool."""
        if self._question is None:
            raise RuntimeError("call reset first")
        if self._last is None:
            answer = parse_answer(self._answer_text) if self._answer_text else None
            result = ArmResult(
                arm="env",
                question_id=self._question.id,
                status="ok" if answer else "no_answer",
                answer=answer,
                tokens=0,
                model_calls=0,
                tool_calls=self._calls,
            )
            self._last, _ = score(self._service, self._question, result)
        return self._last


# What TRL offers the model: every public function of the class but reset and get_reward.
TOOL_NAMES = ("get_facts", "list_filings", "calc", "submit_answer")


def _question(row: Mapping[str, Any]) -> Question:
    required = [
        r if isinstance(r, Required) else Required.model_validate(r)
        for r in row.get("required") or []
    ]
    return Question(
        id=str(row.get("id") or row.get("question_id") or "env"),
        company=str(row["company"]),
        template=row.get("template") or "key_figures",
        period=str(row["period"]),
        as_of=str(row["as_of"]),
        required=required,
        split="dev",
    )


def make_factory(
    snapshot: str = "demo", forbidden_ciks: Iterable[int] = ()
) -> Callable[[], CheckerEnv]:
    """``environment_factory`` for TRL's GRPOTrainer: one environment per rollout, one
    loaded snapshot shared by all of them."""
    service = Service.load(snapshot)
    forbidden = frozenset(forbidden_ciks)
    return lambda: CheckerEnv(service=service, forbidden_ciks=forbidden)
