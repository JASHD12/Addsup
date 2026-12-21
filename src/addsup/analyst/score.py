"""Scoring one answer with the checker: the study's outcome and its guards."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from pydantic import BaseModel, Field

from addsup.analyst.answer import Answer, unlisted
from addsup.analyst.arms.base import ArmResult
from addsup.analyst.question import Question
from addsup.facts.model import parse_as_of
from addsup.service import Service
from addsup.verify.claims import Status, Verdict
from addsup.verify.extract import from_figures
from addsup.verify.match import Checker


class Score(BaseModel):
    question_id: str
    arm: str
    status: str
    stated: int = 0
    unlisted: int = 0
    verified: int = 0
    contradicted: int = 0
    not_checkable: int = 0
    contradicted_share: float | None = Field(
        default=None, description="contradicted / checkable claims of this answer"
    )
    required: int = 0
    required_stated: int = 0
    required_verified: int = 0
    reasons: dict[str, int] = Field(default_factory=dict)
    tokens: int = 0
    model_calls: int = 0
    tool_calls: int = 0


def verdicts_of(
    service: Service, q: Question, answer: Answer, as_of: datetime | None
) -> list[Verdict]:
    claims = []
    for f in answer.figures:
        try:
            claims.extend(from_figures([f.model_dump()], q.company, q.period))
        except (KeyError, ValueError, ArithmeticError):
            continue
    return Checker(service.store, service.companies).check_all(claims, as_of)


def score(service: Service, q: Question, result: ArmResult) -> tuple[Score, list[Verdict]]:
    base = Score(
        question_id=q.id,
        arm=result.arm,
        status=result.status,
        required=len(q.required),
        tokens=result.tokens,
        model_calls=result.model_calls,
        tool_calls=result.tool_calls,
    )
    if result.answer is None:
        return base, []
    answer = result.answer
    verdicts = verdicts_of(service, q, answer, parse_as_of(q.as_of))
    n = Counter(v.status for v in verdicts)
    checkable = n[Status.VERIFIED] + n[Status.CONTRADICTED]
    by_key = {
        (v.claim.metric, v.claim.period, v.claim.basis.value if v.claim.basis else None): v
        for v in verdicts
    }
    stated = verified = 0
    for r in q.required:
        v = by_key.get((r.metric, r.period, r.basis)) or (
            by_key.get((r.metric, r.period, None)) if r.basis is None else None
        )
        if v is None:
            continue
        stated += 1
        verified += v.status is Status.VERIFIED
    return (
        base.model_copy(
            update={
                "stated": len(answer.figures),
                "unlisted": len(unlisted(answer)),
                "verified": n[Status.VERIFIED],
                "contradicted": n[Status.CONTRADICTED],
                "not_checkable": n[Status.NOT_CHECKABLE],
                "contradicted_share": n[Status.CONTRADICTED] / checkable if checkable else None,
                "required_stated": stated,
                "required_verified": verified,
                "reasons": dict(Counter(v.reason.value for v in verdicts)),
            }
        ),
        verdicts,
    )
