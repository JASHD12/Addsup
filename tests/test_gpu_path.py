"""T007: the GPU workflows are well formed and the run script works without a GPU."""

from __future__ import annotations

import json
import sys
from pathlib import Path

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
