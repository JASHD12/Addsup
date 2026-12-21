"""T414: the agent skill names only commands and options the CLI has."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import yaml

from addsup.cli import build_parser

SKILL = Path(__file__).resolve().parents[1] / "skills" / "addsup" / "SKILL.md"


def _parts() -> tuple[dict[str, str], str]:
    text = SKILL.read_text()
    _, front, body = text.split("---", 2)
    return yaml.safe_load(front), body


def test_front_matter() -> None:
    meta, _ = _parts()
    assert meta["name"] == "addsup"
    assert 50 < len(meta["description"]) <= 1024


def test_every_command_parses() -> None:
    _, body = _parts()
    blocks = re.findall(r"```bash\n(.*?)```", body, re.DOTALL)
    lines = [ln.split("#")[0].strip() for b in blocks for ln in b.splitlines()]
    commands = [ln for ln in lines if ln.startswith("addsup ")]
    assert len(commands) >= 4
    parser = build_parser()
    for cmd in commands:
        parser.parse_args(shlex.split(cmd.replace("\\$", "$"))[1:])
