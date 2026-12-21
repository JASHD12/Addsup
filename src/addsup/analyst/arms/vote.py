"""VS: k short V1 drafts at temperature 0.7, the majority value per figure.

All drafts share the one cap. If the cap ends the run early, the vote is over the drafts
that finished (at least one), and the record says how many.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from addsup.analyst.answer import Answer, Figure
from addsup.analyst.arms.base import ArmResult, Run, parse_or_none, prompt
from addsup.analyst.budget import BudgetExceeded
from addsup.analyst.render import phrase


def _key(f: Figure) -> tuple[str, str, str | None]:
    return (f.metric, f.period, f.basis)


def majority(drafts: list[Answer]) -> tuple[Answer, dict[str, Any]]:
    """The draft that agrees with the majority on most figures, with its other figures
    replaced by the majority values (in the list and in the prose)."""
    votes: dict[tuple[str, str, str | None], Counter[tuple[str, str]]] = {}
    for d in drafts:
        for f in d.figures:
            votes.setdefault(_key(f), Counter())[(f.value, f.scale)] += 1
    winner = {k: c.most_common(1)[0][0] for k, c in votes.items()}

    def agreement(d: Answer) -> int:
        return sum(winner.get(_key(f)) == (f.value, f.scale) for f in d.figures)

    base = max(drafts, key=agreement)
    prose = base.prose
    figures = []
    for f in base.figures:
        value, scale = winner[_key(f)]
        if (value, scale) != (f.value, f.scale):
            prose = prose.replace(
                phrase(f.value, f.scale, f.metric), phrase(value, scale, f.metric), 1
            )
            f = f.model_copy(update={"value": value, "scale": scale})
        figures.append(f)
    have = {_key(f) for f in figures}
    figures.extend(
        Figure(metric=k[0], period=k[1], basis=k[2], value=v[0], scale=v[1])
        for k, v in winner.items()
        if k not in have
    )
    info = {"agreement_of_base": agreement(base), "figures_voted": len(votes)}
    return Answer(prose=prose, figures=figures), info


def vs(run: Run) -> ArmResult:
    drafts: list[Answer] = []
    raws: list[str] = []
    capped = False
    for i in range(run.ctx.votes):
        params = run.params(temperature=run.ctx.vote_temperature).model_copy(
            update={"seed": run.ctx.seed * 1000 + i + 1}
        )
        try:
            a = run.agent(
                prompt("analyst"), run.user(run.question.text()), params, name=f"draft-{i + 1}"
            )
        except BudgetExceeded:
            capped = True
            break
        ans = parse_or_none(a.final) if a.finished else None
        if ans is not None:
            drafts.append(ans)
            raws.append(a.final)
    if not drafts:
        return run.result("over_cap" if capped else "no_answer", None)
    answer, info = majority(drafts)
    return run.result(
        "ok",
        answer,
        drafts_done=len(drafts),
        capped=capped,
        drafts=[d.model_dump() for d in drafts],
        **info,
    )
