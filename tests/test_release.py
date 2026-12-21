"""T405: the release pieces: one version, README commands that parse, the licence screen."""

from __future__ import annotations

import importlib.util
import re
import shlex
import tomllib
from pathlib import Path
from types import ModuleType

import addsup
from addsup.cli import build_parser, main

ROOT = Path(__file__).resolve().parents[1]


def _script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_one_version() -> None:
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert meta["project"]["version"] == addsup.__version__


def test_readme_commands_run() -> None:
    readme = (ROOT / "README.md").read_text()
    blocks = re.findall(r"```bash\n(.*?)```", readme, re.DOTALL)
    commands = [
        ln.strip() for b in blocks for ln in b.splitlines() if ln.strip().startswith("uvx addsup")
    ]
    assert len(commands) >= 2
    for cmd in commands:
        argv = shlex.split(cmd)[2:]
        build_parser().parse_args(argv)
        if argv[0] != "mcp":
            argv = [a if a != "examples/demo.md" else str(ROOT / a) for a in argv]
            assert main(argv) in (0, 1)


def test_mcp_name_matches_server_json() -> None:
    import json

    name = json.loads((ROOT / "server.json").read_text())["name"]
    assert f"mcp-name: {name}" in (ROOT / "README.md").read_text()


def test_licence_screen() -> None:
    lic = _script("licences")
    dists = [
        {"name": "fine", "version": "1", "expression": "MIT", "license": "", "classifiers": []},
        {
            "name": "sec-edgar-mcp",
            "version": "1",
            "expression": "",
            "license": "",
            "classifiers": [],
        },
        {
            "name": "x",
            "version": "1",
            "expression": "AGPL-3.0-only",
            "license": "",
            "classifiers": [],
        },
        {
            "name": "y",
            "version": "1",
            "expression": "",
            "license": "",
            "classifiers": ["CC-BY-NC-4.0"],
        },
        {"name": "z", "version": "1", "expression": "", "license": "", "classifiers": []},
    ]
    bad = lic.problems(dists)
    assert [b.split(":")[0] for b in bad] == ["sec-edgar-mcp", "x", "y"]
    assert len(lic.problems(dists, strict=True)) == 4


def test_installed_environment_passes_the_screen() -> None:
    assert _script("licences").problems(_script("licences").collect()) == []
