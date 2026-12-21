"""Reports of a check (T107): every verdict with its fact and filing link, the unbound
numbers, and counts. The report never rewrites a number."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from addsup.verify.claims import Status, Verdict
from addsup.verify.extract import NumberMention


class Summary(BaseModel):
    numbers: int
    claims: int
    verified: int
    contradicted: int
    not_checkable: int
    unbound: int
    contradicted_share_of_checkable: float | None = Field(
        description="contradicted / (verified + contradicted)"
    )


class Report(BaseModel):
    created: str
    snapshot: str
    as_of: str | None
    verdicts: list[Verdict]
    unbound: list[NumberMention] = Field(default_factory=list)
    summary: Summary


def build_report(
    verdicts: list[Verdict],
    unbound: list[NumberMention] | None = None,
    snapshot: str = "",
    as_of: datetime | None = None,
) -> Report:
    unbound = unbound or []
    n = {s: sum(1 for v in verdicts if v.status is s) for s in Status}
    checkable = n[Status.VERIFIED] + n[Status.CONTRADICTED]
    return Report(
        created=datetime.now(UTC).isoformat(timespec="seconds"),
        snapshot=snapshot,
        as_of=as_of.isoformat() if as_of else None,
        verdicts=verdicts,
        unbound=unbound,
        summary=Summary(
            numbers=len(verdicts) + len(unbound),
            claims=len(verdicts),
            verified=n[Status.VERIFIED],
            contradicted=n[Status.CONTRADICTED],
            not_checkable=n[Status.NOT_CHECKABLE],
            unbound=len(unbound),
            contradicted_share_of_checkable=(
                n[Status.CONTRADICTED] / checkable if checkable else None
            ),
        ),
    )


MARK = {Status.VERIFIED: "OK ", Status.CONTRADICTED: "NO ", Status.NOT_CHECKABLE: "?  "}


def _number(v: Verdict) -> str:
    c = v.claim
    scale = "" if c.scale.value == "one" else f" {c.scale.value}"
    unit = {"USD": " USD", "USD/shares": " USD/share", "shares": " shares", "percent": "%"}.get(
        c.unit.value, ""
    )
    return f"{c.written}{scale}{unit}"


def render_text(report: Report) -> str:
    lines = []
    for v in report.verdicts:
        c = v.claim
        head = f"{MARK[v.status]}{c.company} {c.metric} {c.period}: {_number(v)}"
        detail = f"{v.status.value} ({v.reason.value})"
        if v.basis:
            detail += f", basis {v.basis}"
        lines.append(f"{head} -> {detail}")
        if v.fact is not None:
            lines.append(
                f"     filed: {v.expected} [{v.fact.tag}, {v.fact.form} "
                f"{v.fact.accn}, accepted {v.fact.accepted or v.fact.filed}]"
            )
            lines.append(f"     {v.fact.url}")
        if v.other_fact is not None:
            lines.append(
                f"     that value is {v.other_fact.metric} {v.other_fact.period} "
                f"({v.other_fact.accn})"
            )
        if v.note:
            lines.append(f"     note: {v.note}")
    for u in report.unbound:
        lines.append(f"?  unbound number: {u.text!r}")
    s = report.summary
    lines.append(
        f"{s.verified} verified, {s.contradicted} contradicted, {s.not_checkable} not "
        f"checkable, {s.unbound} unbound (snapshot {report.snapshot}"
        + (f", as of {report.as_of})" if report.as_of else ")")
    )
    return "\n".join(lines)


def render_markdown(report: Report, title: str = "AddsUp check") -> str:
    s = report.summary
    lines = [
        f"### {title}",
        "",
        f"{s.verified} verified, {s.contradicted} contradicted, {s.not_checkable} not "
        f"checkable, {s.unbound} unbound. Snapshot `{report.snapshot}`.",
        "",
        "| | Claim | Number | Verdict | Filed value | Filing |",
        "|---|---|---|---|---|---|",
    ]
    for v in report.verdicts:
        c = v.claim
        link = f"[{v.fact.accn}]({v.fact.url})" if v.fact else ""
        lines.append(
            f"| {MARK[v.status].strip() or '?'} | {c.company} {c.metric} {c.period} | "
            f"{_number(v)} | {v.status.value} ({v.reason.value}) | "
            f"{v.expected if v.expected is not None else ''} | {link} |"
        )
    for u in report.unbound:
        lines.append(f"| ? | unbound | {u.text} | | | |")
    return "\n".join(lines) + "\n"
