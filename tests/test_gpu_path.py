"""T007: the GPU workflows are well formed and the run script works without a GPU."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gpu"))
sys.path.insert(0, str(ROOT / "scripts"))

import gpu_log  # noqa: E402
import run as gpu_run  # noqa: E402


def test_smoke_runs_without_gpu(tmp_path: Path) -> None:
    assert gpu_run.main(["smoke", "--out", str(tmp_path), "--commit", "abc1234"]) == 0
    result = json.loads((tmp_path / "result.json").read_text())
    assert result["task"] == "smoke" and result["commit"] == "abc1234"


def test_gpu_log_row(tmp_path: Path) -> None:
    res = tmp_path / "result.json"
    res.write_text(
        json.dumps(
            {
                "task": "vllm-pilot",
                "commit": "abcdef0123",
                "started": "2026-12-22T10:00:00+00:00",
                "nvidia_smi": "Tesla T4, 550.54, 15360 MiB",
                "torch": "2.9",
                "cuda": "12.8",
                "vllm": "0.35.0",
                "runs": [{"tokens_per_second": 20.5}, {"tokens_per_second": 120.0}],
            }
        )
    )
    log = tmp_path / "GPU_LOG.md"
    assert gpu_log.main([str(res), "--log", str(log), "--quota", "28 h"]) == 0
    text = log.read_text()
    assert "Tesla T4" in text and "20.5, 120.0" in text


def test_kernel_has_placeholders() -> None:
    src = (ROOT / "gpu" / "kernel" / "kernel.py").read_text()
    for p in ("__REPO__", "__COMMIT__", "__TASK__", '"__ARGS__"'):
        assert p in src


def test_workflows_use_kaggle_secrets_only_there() -> None:
    start = (ROOT / ".github" / "workflows" / "gpu-start.yml").read_text()
    assert "secrets.KAGGLE_KEY" in start and "workflow_dispatch" in start
    assert "NvidiaTeslaT4" in start


def _serving_args(comparison: str, tmp_path: Path) -> list[str]:
    return [
        "serving",
        "--out",
        str(tmp_path),
        "--comparison",
        comparison,
        "--revision",
        "abc",
        "--awq-model",
        "org/model-AWQ",
        "--gguf-repo",
        "org/model-GGUF",
        "--gguf-files",
        "f16=m-f16.gguf,q8_0=m-q8.gguf,q5_k_m=m-q5.gguf,q4_k_m=m-q4.gguf",
    ]


def _plan(comparison: str, tmp_path: Path) -> list[dict[str, Any]]:
    import argparse

    captured: dict[str, argparse.Namespace] = {}

    def fake(args: argparse.Namespace) -> dict[str, object]:
        captured["args"] = args
        return {}

    saved = gpu_run.TASKS["serving"]
    gpu_run.TASKS["serving"] = fake
    try:
        gpu_run.main(_serving_args(comparison, tmp_path))
    finally:
        gpu_run.TASKS["serving"] = saved
    return gpu_run.serving_plan(captured["args"])


def test_serving_plans(tmp_path: Path) -> None:
    precision = _plan("precision", tmp_path)
    assert [s["name"] for s in precision] == ["fp16", "awq4", "f16", "q8_0", "q5_k_m", "q4_k_m"]
    assert all(len(s["measures"]) == 2 for s in precision)
    assert "--revision" in precision[0]["server"]
    assert precision[2]["engine"] == "llamacpp"

    prefix = _plan("prefix", tmp_path)
    flags = [s["server"][-3] for s in prefix]
    assert flags == ["--enable-prefix-caching", "--no-enable-prefix-caching"]

    constrained = _plan("constrained", tmp_path)[0]["measures"]
    assert [m[m.index("--constraint") + 1] for m in constrained] == ["free", "json", "grammar"]

    engines = _plan("engines", tmp_path)
    assert [s["name"] for s in engines] == ["vllm-fp16", "llamacpp-f16"]

    capacity = _plan("capacity", tmp_path)[0]["measures"]
    assert capacity[0][0] == "capacity"
    for plan in (precision, prefix, engines):
        for st in plan:
            for m in st["measures"]:
                if m[0] == "e2e":
                    assert "--study" in m, "Study 3 refuses study companies"
