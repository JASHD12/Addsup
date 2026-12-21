"""Scripts that run on the free GPU (T007), one per task, each writing result.json.

    python gpu/run.py smoke --out /kaggle/working --commit <sha>
    python gpu/run.py vllm-pilot --out /kaggle/working --commit <sha> --model <hf id>

``smoke`` records the card, driver and library versions. ``vllm-pilot`` installs vLLM, serves
the candidate model with ``--dtype=half`` (a T4 has no bfloat16) and measures tokens per
second at 1 and 8 parallel requests. The fallbacks of T007 are separate tasks:
``vllm-pilot --vllm-version 0.32.0`` and ``llamacpp-pilot``.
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
        import torch  # type: ignore[import-not-found]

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


def llamacpp_pilot(args: argparse.Namespace) -> dict[str, Any]:
    return {"task": "llamacpp-pilot", "note": "fallback 2 of T007; not run yet", **gpu_info()}


TASKS: dict[str, Callable[[argparse.Namespace], dict[str, Any]]] = {
    "smoke": smoke,
    "vllm-pilot": vllm_pilot,
    "llamacpp-pilot": llamacpp_pilot,
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("task", choices=sorted(TASKS))
    ap.add_argument("--out", default=".")
    ap.add_argument("--commit", default="")
    ap.add_argument("--model", default="Qwen/Qwen3-4B-Instruct-2507")
    ap.add_argument("--vllm-version", default="")
    ap.add_argument("--max-len", type=int, default=8192)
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
