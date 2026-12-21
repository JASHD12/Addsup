"""Command line entry point. Subcommands arrive with their tasks (T107 and later)."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from addsup import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="addsup",
        description="Check numbers written about listed companies against SEC filings.",
    )
    parser.add_argument("--version", action="version", version=f"addsup {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
