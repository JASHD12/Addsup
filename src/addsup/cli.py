"""Command line: ``addsup facts | history | verify | verify-claims | link | study run``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from addsup import __version__
from addsup.facts.model import parse_as_of
from addsup.verify.claims import BasisRequest
from addsup.verify.report import render_markdown, render_text


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--snapshot",
        help="snapshot directory, or 'demo' (default: $ADDSUP_SNAPSHOT, then data/snapshot/latest)",
    )
    p.add_argument("--as-of", help="only filings accepted by then (date or ISO time)")
    p.add_argument("--json", action="store_true", help="print JSON")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="addsup",
        description="Check numbers written about listed companies against SEC filings.",
    )
    parser.add_argument("--version", action="version", version=f"addsup {__version__}")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("facts", help="the ten metrics of a company for one period")
    p.add_argument("company")
    p.add_argument("period", help="e.g. FY2024 or Q3 FY2025")
    _common(p)

    p = sub.add_parser("history", help="every filed version of one figure")
    p.add_argument("company")
    p.add_argument("metric")
    p.add_argument("period")
    _common(p)

    p = sub.add_parser("verify", help="check the numbers in a text")
    p.add_argument("text", nargs="?", help="the text (or use --file, or stdin)")
    p.add_argument("--file", type=Path)
    p.add_argument("--company", help="default company when the text names none")
    p.add_argument("--period", help="default period when the text names none")
    p.add_argument("--basis", choices=[b.value for b in BasisRequest])
    p.add_argument("--markdown", action="store_true")
    _common(p)

    p = sub.add_parser("verify-claims", help="check claims or figures from a JSON file")
    p.add_argument("file", type=Path, help="JSON list of claims or figures ('-' for stdin)")
    p.add_argument("--company")
    p.add_argument("--period")
    p.add_argument("--basis", choices=[b.value for b in BasisRequest])
    _common(p)

    p = sub.add_parser("link", help="rank the filed facts a number in a sentence refers to")
    p.add_argument("text")
    p.add_argument("--company", required=True)
    p.add_argument("--top", type=int, default=5)
    _common(p)

    p = sub.add_parser("mcp", help="run the MCP server (stdio, or --http)")
    p.add_argument("--http", action="store_true")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)

    p = sub.add_parser("study", help="study runs (from the repository)")
    p.add_argument("action", choices=["run"])
    p.add_argument("--dev", action="store_true", help="development companies only")
    p.add_argument(
        "--model",
        default="fake",
        help="fake, or openai:<base_url>:<model>[@revision] for a served model",
    )
    p.add_argument("--arms", default="all")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--snapshot", default="demo")
    p.add_argument("--questions", type=Path, default=None, help="questions.yaml or JSONL")
    p.add_argument("--cap", type=int, default=12_000, help="token cap per answer")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--votes", type=int, default=5)
    p.add_argument("--repeat-share", type=float, default=0.0, help="share of items run twice")
    p.add_argument(
        "--records",
        type=Path,
        default=None,
        help="record root (default: study/records; data/dryrun/records for the fake model)",
    )
    p.add_argument("--cache", type=Path, default=None, help="content-addressed cache dir")
    return parser


def _print(obj: Any) -> None:
    if hasattr(obj, "model_dump_json"):
        print(obj.model_dump_json(indent=1))
    else:
        print(json.dumps(obj, indent=1, default=str))


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "mcp":
        try:
            from addsup.mcp_server import main as mcp_main
        except ImportError:
            print("the MCP server needs the extra: pip install 'addsup[mcp]'", file=sys.stderr)
            return 2
        argv2 = ["--host", args.host, "--port", str(args.port)] + (["--http"] if args.http else [])
        return mcp_main(argv2)
    if args.command == "study":
        if Path("study/runner.py").is_file() and "" not in sys.path:
            sys.path.insert(0, str(Path.cwd()))
        try:
            from study.runner import run_from_cli
        except ImportError:
            print("addsup study run works from a clone of the repository", file=sys.stderr)
            return 2
        return int(run_from_cli(args))

    from addsup.service import Service

    try:
        service = Service.load(args.snapshot)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2
    as_of = parse_as_of(args.as_of) if args.as_of else None
    try:
        if args.command == "history":
            h = service.history(args.company, args.metric, args.period, as_of)
            if args.json:
                _print(h)
                return 0
            print(
                f"{h.company} {h.metric} {h.period} ({h.tag or '-'}, {h.unit or '-'})"
                + (f", as of {h.as_of}" if h.as_of else "")
            )
            if h.message:
                print(f"  {h.message}")
            for v in h.versions:
                f = v.fact
                print(
                    f"  {v.value:>16}  {v.kind:<17} {v.basis:<15} {f.form} {f.accn} "
                    f"accepted {f.accepted or f.filed}"
                )
                print(f"  {'':>16}  {f.url}")
            return 0
        if args.command == "facts":
            out = service.facts(args.company, args.period, as_of)
            if args.json:
                _print([h.model_dump(mode="json") for h in out])
                return 0
            for h in out:
                vals = " -> ".join(f"{v.value} ({v.basis})" for v in h.versions) or (
                    h.message or "-"
                )
                print(f"{h.metric:<20} {vals}")
            return 0
        if args.command == "verify":
            text = args.text
            if args.file:
                text = args.file.read_text()
            if text is None:
                text = sys.stdin.read()
            basis = BasisRequest(args.basis) if args.basis else None
            report = service.verify_text(text, args.company, args.period, as_of, basis=basis)
        elif args.command == "verify-claims":
            raw = sys.stdin.read() if str(args.file) == "-" else args.file.read_text()
            loaded: Any = json.loads(raw)
            if isinstance(loaded, dict):
                loaded = loaded.get("claims", loaded.get("figures", []))
            items: list[dict[str, Any]] = list(loaded or [])
            basis = BasisRequest(args.basis) if args.basis else None
            if items and "kind" not in items[0] and "unit" not in items[0]:
                report = service.verify_figures(items, args.company, args.period, as_of)
            else:
                report = service.verify_claims(items, as_of, basis)
        elif args.command == "link":
            from addsup.linker.rules import link_text

            _print(link_text(service, args.text, args.company, as_of, args.top))
            return 0
        else:
            parser.error(f"unknown command {args.command}")
    except LookupError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.json:
        _print(report)
    elif getattr(args, "markdown", False):
        print(render_markdown(report))
    else:
        print(render_text(report))
    return 1 if report.summary.contradicted else 0


if __name__ == "__main__":
    raise SystemExit(main())
