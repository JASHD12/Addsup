"""T110: the checker and the referee never import each other."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "__import__"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            roots.add(node.args[0].value.split(".")[0])
    return roots


def python_files(*dirs: str) -> list[Path]:
    return [p for d in dirs for p in sorted((ROOT / d).rglob("*.py"))]


@pytest.mark.parametrize("path", python_files("referee"), ids=lambda p: p.name)
def test_referee_imports_nothing_of_ours(path: Path) -> None:
    assert not imported_roots(path) & {"addsup", "study", "scripts", "tests"}, path


@pytest.mark.parametrize(
    "path", python_files("src", "study", "scripts", "tests"), ids=lambda p: str(p)
)
def test_nothing_of_ours_imports_the_referee(path: Path) -> None:
    assert "referee" not in imported_roots(path), path


def test_detector_sees_imports() -> None:
    tmp = ROOT / "tests" / "fixtures"
    src = "import referee.check\nfrom addsup import x\n__import__('study.y')\n"
    probe = tmp / "_probe_imports.txt"
    probe.write_text(src, encoding="utf-8")
    try:
        assert imported_roots(probe) == {"referee", "addsup", "study"}
    finally:
        probe.unlink()
