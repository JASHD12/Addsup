"""Scripts that run on the free GPU (T007), one per task, each writing result.json.

    python gpu/run.py smoke --out /kaggle/working --commit <sha>
    python gpu/run.py vllm-pilot --out /kaggle/working --commit <sha> --model <hf id>

``smoke`` records the card, driver and library versions. ``vllm-pilot`` installs vLLM, serves
the candidate model with ``--dtype=half`` (a T4 has no bfloat16) and measures tokens per
second at 1 and 8 parallel requests. The fallbacks of T007 are separate tasks:
``vllm-pilot --vllm-version 0.32.0`` and ``llamacpp-pilot``. ``study1`` is the main run of
Study 1 (T306), only after the registration tag.
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def run(cmd: list[str], timeout: float | None = None) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"error: {exc}"
    return (out.stdout + out.stderr).strip()


def gpu_info() -> dict[str, Any]:
    info: dict[str, Any] = {"python": sys.version.split()[0], "platform": platform.platform()}
    if shutil.which("nvidia-smi"):
        info["nvidia_smi"] = run(
            ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"]
        )
    try:
        import torch

        info["torch"] = torch.__version__
        info["cuda"] = torch.version.cuda
        info["gpus"] = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
    except Exception as exc:
        info["torch"] = f"unavailable: {exc}"
    return info


def smoke(args: argparse.Namespace) -> dict[str, Any]:
    return {"task": "smoke", **gpu_info()}


def _post(url: str, body: dict[str, Any], timeout: float = 600) -> dict[str, Any]:
    import urllib.request

    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data: dict[str, Any] = json.loads(resp.read())
        return data


def wait_ready(url: str, seconds: float = 1200) -> bool:
    import urllib.request

    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=5):
                return True
        except Exception:
            time.sleep(5)
    return False


def throughput(call: Callable[[], dict[str, Any]], parallel: int, n: int) -> dict[str, float]:
    start = time.time()
    tokens = 0
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        for out in pool.map(lambda _: call(), range(n)):
            tokens += int(out.get("usage", {}).get("completion_tokens", 0))
    took = time.time() - start
    return {
        "parallel": parallel,
        "requests": n,
        "seconds": round(took, 2),
        "completion_tokens": tokens,
        "tokens_per_second": round(tokens / took, 2),
    }


def vllm_pilot(args: argparse.Namespace) -> dict[str, Any]:
    spec = f"vllm=={args.vllm_version}" if args.vllm_version else "vllm"
    install = run([sys.executable, "-m", "pip", "install", "-q", spec], timeout=1800)
    version = run([sys.executable, "-c", "import vllm; print(vllm.__version__)"])
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "vllm.entrypoints.openai.api_server",
            "--model",
            args.model,
            "--dtype",
            "half",
            "--max-model-len",
            str(args.max_len),
            "--port",
            "8000",
            "--gpu-memory-utilization",
            "0.9",
        ],
        stdout=open(Path(args.out) / "vllm.log", "w"),  # noqa: SIM115 - lives with the server
        stderr=subprocess.STDOUT,
    )
    result: dict[str, Any] = {
        "task": "vllm-pilot",
        "model": args.model,
        "vllm": version,
        "install_tail": install[-2000:],
        **gpu_info(),
    }
    try:
        if not wait_ready("http://127.0.0.1:8000/v1/models"):
            result["error"] = "server did not start; see vllm.log"
            return result
        body = {
            "model": args.model,
            "max_tokens": 256,
            "temperature": 0,
            "messages": [{"role": "user", "content": "Summarise what a 10-K filing is."}],
        }

        def call() -> dict[str, Any]:
            return _post("http://127.0.0.1:8000/v1/chat/completions", body)

        result["runs"] = [throughput(call, 1, 4), throughput(call, 8, 16)]
    finally:
        server.terminate()
    return result


def study1(args: argparse.Namespace) -> dict[str, Any]:
    """T306: serve the chosen model (pinned revision) and run ``addsup study run`` on it.

    The repository is checked out at the tagged commit by the kernel; the snapshot comes
    in as a Kaggle data source (``--snapshot``). Restartable: the runner skips answers
    already in its partial file, so a rerun of the kernel continues where it stopped.
    """
    spec = f"vllm=={args.vllm_version}" if args.vllm_version else "vllm"
    install = run([sys.executable, "-m", "pip", "install", "-q", spec, "-e", "."], timeout=2400)
    cmd = [
        sys.executable,
        "-m",
        "vllm.entrypoints.openai.api_server",
        "--model",
        args.model,
        "--dtype",
        "half",
        "--max-model-len",
        str(args.max_len),
        "--port",
        "8000",
        "--gpu-memory-utilization",
        "0.9",
        "--tensor-parallel-size",
        str(args.tp),
        "--enable-auto-tool-choice",
        "--tool-call-parser",
        args.tool_parser,
        "--seed",
        "0",
    ]
    if args.revision:
        cmd += ["--revision", args.revision]
    server = subprocess.Popen(
        cmd,
        stdout=open(Path(args.out) / "vllm.log", "w"),  # noqa: SIM115 - lives with the server
        stderr=subprocess.STDOUT,
    )
    result: dict[str, Any] = {
        "task": "study1",
        "model": args.model,
        "revision": args.revision,
        "install_tail": install[-2000:],
        **gpu_info(),
    }
    try:
        if not wait_ready("http://127.0.0.1:8000/v1/models"):
            result["error"] = "server did not start; see vllm.log"
            return result
        model_spec = f"openai:http://127.0.0.1:8000/v1:{args.model}"
        if args.revision:
            model_spec += f"@{args.revision}"
        study_cmd = [
            sys.executable,
            "-m",
            "addsup.cli",
            "study",
            "run",
            "--model",
            model_spec,
            "--snapshot",
            args.snapshot,
            "--questions",
            args.questions,
            "--cap",
            str(args.cap),
            "--repeat-share",
            "0.2",
            "--records",
            str(Path(args.out) / "records"),
        ]
        if args.arms:
            study_cmd += ["--arms", args.arms]
        if args.dev:
            study_cmd.append("--dev")
        result["study_tail"] = run(study_cmd)[-4000:]
    finally:
        server.terminate()
    return result


def llamacpp_pilot(args: argparse.Namespace) -> dict[str, Any]:
    return {"task": "llamacpp-pilot", "note": "fallback 2 of T007; not run yet", **gpu_info()}


def linker(args: argparse.Namespace) -> dict[str, Any]:
    """T506: one registered linker run (train, then evaluate against the baselines), with
    curves in Trackio. The data set comes in as a Kaggle data source (``--snapshot`` is its
    directory); ``--model`` is the base encoder id and ``--revision`` its pinned revision."""
    pins = [
        "sentence-transformers==6.3.0",
        "datasets",
        "tokenizers",
        "trackio",
        "onnxruntime==1.32.0",
        "onnx",
    ]
    install = run([sys.executable, "-m", "pip", "install", "-q", *pins, "-e", "."], timeout=2400)
    out = str(Path(args.out) / "run")
    flags = args.arms.split(",") if args.arms else []
    train = [
        sys.executable,
        "-m",
        "scripts.linker_run",
        "train",
        "--data",
        args.snapshot,
        "--out",
        out,
        "--base",
        args.model,
        "--revision",
        args.revision,
        "--seed",
        str(args.seed),
    ]
    train += [f"--{f}" for f in flags if f in ("shapes", "cpt", "scratch")]
    log = run(train, timeout=8 * 3600)
    ev = run(
        [
            sys.executable,
            "-m",
            "scripts.linker_run",
            "evaluate",
            "--data",
            args.snapshot,
            "--ranker",
            "rules",
            "--ranker",
            "bm25",
            "--ranker",
            f"linker:{out}",
            "--base-model",
            f"{args.model}@{args.revision}",
            "--records",
            str(Path(args.out) / "records"),
        ],
        timeout=4 * 3600,
    )
    return {
        "task": "linker",
        "install_tail": install[-1500:],
        "train_tail": log[-3000:],
        "eval_tail": ev[-3000:],
        **gpu_info(),
    }


TASKS: dict[str, Callable[[argparse.Namespace], dict[str, Any]]] = {
    "linker": linker,
    "smoke": smoke,
    "vllm-pilot": vllm_pilot,
    "llamacpp-pilot": llamacpp_pilot,
    "study1": study1,
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("task", choices=sorted(TASKS))
    ap.add_argument("--out", default=".")
    ap.add_argument("--commit", default="")
    ap.add_argument("--model", default="Qwen/Qwen3-4B-Instruct-2507")
    ap.add_argument("--vllm-version", default="")
    ap.add_argument("--max-len", type=int, default=8192)
    ap.add_argument("--revision", default="")
    ap.add_argument("--tp", type=int, default=1, help="tensor parallel size (2 for two T4)")
    ap.add_argument("--tool-parser", default="hermes")
    ap.add_argument("--snapshot", default="data/snapshot/latest")
    ap.add_argument("--questions", default="study/questions.yaml")
    ap.add_argument("--cap", type=int, default=12_000)
    ap.add_argument("--arms", default="")
    ap.add_argument("--dev", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    started = datetime.now(UTC)
    result = TASKS[args.task](args)
    result.update(
        {
            "commit": args.commit,
            "started": started.isoformat(),
            "finished": datetime.now(UTC).isoformat(),
        }
    )
    Path(args.out).mkdir(parents=True, exist_ok=True)
    (Path(args.out) / "result.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
