"""The GitHub Action (T411): check the figures in Markdown files against a pinned snapshot.

    python -m addsup.action --files "docs/**/*.md" --snapshot <dir> --fail-on contradicted

A file can name its default company and period in a comment, anywhere in the file:

    <!-- addsup: company=EXMP period=FY2024 as-of=2025-06-30 -->

The summary goes to `$GITHUB_STEP_SUMMARY` (or stdout), contradicted numbers become
`::error` annotations at their line, and the exit code follows `--fail-on`.
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from addsup.facts.model import parse_as_of
from addsup.service import Service
from addsup.verify.claims import Status
from addsup.verify.report import Report, render_markdown

DIRECTIVE = re.compile(r"<!--\s*addsup:(?P<body>[^>]*)-->", re.IGNORECASE)
FAIL_ON = ("never", "contradicted", "not-checkable")


@dataclass
class FileResult:
    path: str
    report: Report
    text: str


def directives(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in DIRECTIVE.finditer(text):
        for part in m.group("body").split():
            if "=" in part:
                k, v = part.split("=", 1)
                out[k.strip().lower()] = v.strip()
    return out


def strip_markup(text: str) -> str:
    """Blank out code blocks and comments so their numbers are not read; offsets are kept."""

    def blank(m: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))

    text = re.sub(r"```.*?```", blank, text, flags=re.DOTALL)
    return re.sub(r"<!--.*?-->", blank, text, flags=re.DOTALL)


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def check_file(
    service: Service,
    path: str,
    company: str | None,
    period: str | None,
    as_of: str | None,
) -> FileResult:
    raw = Path(path).read_text(encoding="utf-8")
    d = directives(raw)
    when = d.get("as-of") or as_of
    report = service.verify_text(
        strip_markup(raw),
        company=d.get("company") or company,
        period=d.get("period") or period,
        as_of=parse_as_of(when) if when else None,
    )
    return FileResult(path, report, raw)


def error_lines(result: FileResult) -> list[str]:
    out = []
    for v in result.report.verdicts:
        if v.status is not Status.CONTRADICTED:
            continue
        c = v.claim
        line = line_of(result.text, c.span.start) if c.span else 1
        written = c.span.text if c.span else str(c.value)
        msg = f"{c.company} {c.metric} {c.period}: written {written}, filed {v.expected}"
        msg += f" ({v.reason.value})"
        out.append(f"::error file={result.path},line={line},title=AddsUp::{msg}")
    return out


def summary(results: list[FileResult], snapshot: str) -> str:
    total = {s: 0 for s in Status}
    for r in results:
        for v in r.report.verdicts:
            total[v.status] += 1
    head = [
        "## AddsUp",
        "",
        f"{len(results)} files against snapshot `{snapshot}`: "
        f"{total[Status.VERIFIED]} verified, {total[Status.CONTRADICTED]} contradicted, "
        f"{total[Status.NOT_CHECKABLE]} not checkable.",
        "",
    ]
    body = [render_markdown(r.report, title=f"`{r.path}`") for r in results if r.report.verdicts]
    return "\n".join(head) + "\n" + "\n".join(body)


def failed(results: list[FileResult], fail_on: str) -> bool:
    statuses = {v.status for r in results for v in r.report.verdicts}
    if fail_on == "contradicted":
        return Status.CONTRADICTED in statuses
    if fail_on == "not-checkable":
        return bool(statuses & {Status.CONTRADICTED, Status.NOT_CHECKABLE})
    return False


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    p.add_argument("--files", default="**/*.md", help="glob patterns, separated by spaces")
    p.add_argument("--snapshot", default=os.environ.get("ADDSUP_SNAPSHOT", "demo"))
    p.add_argument("--company")
    p.add_argument("--period")
    p.add_argument("--as-of")
    p.add_argument("--fail-on", choices=FAIL_ON, default="never")
    args = p.parse_args(argv)

    paths = sorted(
        {
            f
            for pat in args.files.split()
            for f in glob.glob(pat, recursive=True)
            if f.endswith(".md")
        }
    )
    service = Service.load(args.snapshot)
    results = [check_file(service, f, args.company, args.period, args.as_of) for f in paths]
    for a in (a for r in results for a in error_lines(r)):
        print(a)
    text = summary(results, service.snapshot)
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
    return 1 if failed(results, args.fail_on) else 0


if __name__ == "__main__":
    raise SystemExit(main())
