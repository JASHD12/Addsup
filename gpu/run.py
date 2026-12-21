"""Scripts that run on the free GPU (T007), one per task, each writing result.json.

    python gpu/run.py smoke --out /kaggle/working --commit <sha>
    python gpu/run.py vllm-pilot --out /kaggle/working --commit <sha> --model <hf id>

``smoke`` records the card, driver and library versions. ``vllm-pilot`` installs vLLM, serves
the candidate model with ``--dtype=half`` (a T4 has no bfloat16) and measures tokens per
second at 1 and 8 parallel requests. The fallbacks of T007 are separate tasks:
``vllm-pilot --vllm-version 0.32.0`` and ``llamacpp-pilot``. ``study1`` is the main run of
Study 1 (T306), only after the registration tag. ``serving --comparison <name>`` runs one
comparison of Study 3 (T603 to T606), only after its tag.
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


# Study 3 (T603 to T606)

COMPARISONS = ("precision", "capacity", "prefix", "constrained", "engines")
LLAMACPP_TAG = "b13559"  # latest llama.cpp release tag on 21 December 2026


def vllm_cmd(model: str, revision: str, max_len: int, port: int, extra: list[str]) -> list[str]:
    cmd = [
        sys.executable,
        "-m",
        "vllm.entrypoints.openai.api_server",
        "--model",
        model,
        "--dtype",
        "half",
        "--max-model-len",
        str(max_len),
        "--port",
        str(port),
        "--gpu-memory-utilization",
        "0.9",
        "--enable-auto-tool-choice",
        "--tool-call-parser",
        "hermes",
        "--seed",
        "0",
        *extra,
    ]
    if revision:
        cmd += ["--revision", revision]
    return cmd


def llamacpp_cmd(gguf: str, max_len: int, port: int, parallel: int = 8) -> list[str]:
    return [
        "llama.cpp/build/bin/llama-server",
        "-m",
        gguf,
        "--port",
        str(port),
        "-ngl",
        "99",
        "-c",
        str(max_len * parallel),
        "-np",
        str(parallel),
        "--jinja",
        "--seed",
        "0",
    ]


def serving_plan(args: argparse.Namespace) -> list[dict[str, Any]]:
    """The server settings of one comparison and the measurements under each.

    Each step: ``name``, ``engine``, ``server`` (command), ``gguf`` (file to fetch, or
    empty) and ``measures`` (argument lists for ``scripts.serving``). Pure, so the plan is
    tested without a GPU."""
    port = 8000
    url = f"http://127.0.0.1:{port}/v1"
    rec = str(Path(args.out) / "records")
    replay = str(Path(args.snapshot) / "replay.jsonl")
    model = f"{args.model}@{args.revision}" if args.revision else args.model
    common = [
        "--url",
        url,
        "--records",
        rec,
        "--hourly-price",
        str(args.hourly_price),
        "--price-source",
        args.price_source,
        "--deadline",
        str(args.deadline),
    ]

    def replay_m(name: str, engine: str, served: str, *extra: str) -> list[str]:
        return [
            "replay",
            *common,
            "--model",
            served,
            "--engine",
            engine,
            "--replay",
            replay,
            "--setting",
            f"comparison={args.comparison}",
            "--setting",
            f"config={name}",
            *extra,
        ]

    def e2e_m(name: str, engine: str, served: str) -> list[str]:
        return [
            "e2e",
            *common,
            "--model",
            served,
            "--engine",
            engine,
            "--snapshot",
            args.snapshot,
            "--questions",
            args.questions,
            "--study",
            args.study,
            "--concurrency",
            "4",
            "--setting",
            f"comparison={args.comparison}",
            "--setting",
            f"config={name}",
        ]

    def vllm(name: str, extra: list[str], served_model: str = "") -> dict[str, Any]:
        m = served_model or args.model
        return {
            "name": name,
            "engine": "vllm",
            "server": vllm_cmd(m, "" if served_model else args.revision, args.max_len, port, extra),
            "served": m if served_model else model,
            "gguf": "",
        }

    def gguf(name: str, file: str) -> dict[str, Any]:
        return {
            "name": name,
            "engine": "llamacpp",
            "server": llamacpp_cmd(f"models/{file}", args.max_len, port),
            "served": f"{args.gguf_repo}/{file}",
            "gguf": file,
        }

    c = args.comparison
    steps: list[dict[str, Any]] = []
    if c == "precision":
        steps.append(vllm("fp16", []))
        if args.awq_model:
            steps.append(vllm("awq4", ["--quantization", "awq"], args.awq_model))
        for q, f in _ggufs(args.gguf_files):
            steps.append(gguf(q, f))
        for st in steps:
            st["measures"] = [
                e2e_m(st["name"], st["engine"], st["served"]),
                replay_m(st["name"], st["engine"], st["served"], "--concurrency", "4"),
            ]
    elif c == "capacity":
        st = vllm("fp16", [])
        st["measures"] = [
            ["capacity", *replay_m("fp16", "vllm", st["served"])[1:], "--shape", "mixed"]
        ]
        steps.append(st)
    elif c == "prefix":
        for name, flag in (
            ("prefix-on", "--enable-prefix-caching"),
            ("prefix-off", "--no-enable-prefix-caching"),
        ):
            st = vllm(name, [flag])
            st["measures"] = [
                replay_m(name, "vllm", st["served"], "--shape", sh, "--concurrency", "4")
                for sh in ("repeated", "mixed")
            ]
            steps.append(st)
    elif c == "constrained":
        st = vllm("fp16", [])
        st["measures"] = [
            replay_m(
                f"constraint-{k}",
                "vllm",
                st["served"],
                "--constrained-only",
                "--constraint",
                k,
                "--concurrency",
                "4",
            )
            for k in ("free", "json", "grammar")
        ]
        steps.append(st)
    elif c == "engines":
        st = vllm("vllm-fp16", [])
        same = [f for q, f in _ggufs(args.gguf_files) if q == "f16"]
        steps.append(st)
        if same:
            steps.append(gguf("llamacpp-f16", same[0]))
        for st in steps:
            st["measures"] = [
                replay_m(st["name"], st["engine"], st["served"], "--concurrency", str(n))
                for n in (1, 8)
            ] + [e2e_m(st["name"], st["engine"], st["served"])]
    else:
        raise ValueError(c)
    return steps


def _ggufs(spec: str) -> list[tuple[str, str]]:
    """``q8_0=file.gguf,q5_k_m=file.gguf`` to pairs."""
    out = []
    for part in filter(None, spec.split(",")):
        q, _, f = part.partition("=")
        out.append((q, f))
    return out


def serving(args: argparse.Namespace) -> dict[str, Any]:
    """One comparison of Study 3 on the free card, after the registration tag."""
    plan = serving_plan(args)
    pins = ["-e", "."]
    if any(st["engine"] == "vllm" for st in plan):
        pins.insert(0, f"vllm=={args.vllm_version}" if args.vllm_version else "vllm")
    install = run([sys.executable, "-m", "pip", "install", "-q", *pins], timeout=2400)
    result: dict[str, Any] = {
        "task": "serving",
        "comparison": args.comparison,
        "model": args.model,
        "revision": args.revision,
        "install_tail": install[-1500:],
        "steps": [],
        **gpu_info(),
    }
    if any(st["engine"] == "llamacpp" for st in plan):
        result["llamacpp"] = LLAMACPP_TAG
        result["llamacpp_build"] = run(
            [
                "bash",
                "-c",
                f"git clone --depth 1 --branch {LLAMACPP_TAG} "
                "https://github.com/ggml-org/llama.cpp && cmake -S llama.cpp -B llama.cpp/build "
                "-DGGML_CUDA=ON && cmake --build llama.cpp/build -j --target llama-server",
            ],
            timeout=3600,
        )[-1500:]
    for st in plan:
        if st["gguf"]:
            run(
                [
                    sys.executable,
                    "-c",
                    "import sys; from huggingface_hub import hf_hub_download as d; "
                    "d(sys.argv[1], sys.argv[2], revision=sys.argv[3] or None, local_dir='models')",
                    args.gguf_repo,
                    st["gguf"],
                    args.gguf_revision,
                ],
                timeout=3600,
            )
        log = Path(args.out) / f"server-{st['name']}.log"
        server = subprocess.Popen(
            st["server"],
            stdout=open(log, "w"),  # noqa: SIM115 - lives with the server
            stderr=subprocess.STDOUT,
        )
        step: dict[str, Any] = {"name": st["name"], "engine": st["engine"], "runs": []}
        try:
            ready = (
                "http://127.0.0.1:8000/v1/models"
                if st["engine"] == "vllm"
                else ("http://127.0.0.1:8000/health")
            )
            if not wait_ready(ready):
                step["error"] = f"server did not start; see {log.name}"
            else:
                for m in st["measures"]:
                    out = run([sys.executable, "-m", "scripts.serving", *m], timeout=4 * 3600)
                    step["runs"].append(out[-1000:])
        finally:
            server.terminate()
            server.wait(timeout=120)
        result["steps"].append(step)
    return result


TASKS: dict[str, Callable[[argparse.Namespace], dict[str, Any]]] = {
    "linker": linker,
    "serving": serving,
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
    ap.add_argument("--comparison", choices=COMPARISONS, default="precision")
    ap.add_argument("--awq-model", default="", help="pinned 4-bit AWQ id of the same model")
    ap.add_argument("--gguf-repo", default="")
    ap.add_argument("--gguf-revision", default="")
    ap.add_argument("--gguf-files", default="", help="q8_0=a.gguf,q5_k_m=b.gguf,...")
    ap.add_argument("--study", default="data/companies/companies.csv")
    ap.add_argument("--deadline", type=float, default=120.0)
    ap.add_argument("--hourly-price", type=float, default=0.0)
    ap.add_argument("--price-source", default="")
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
