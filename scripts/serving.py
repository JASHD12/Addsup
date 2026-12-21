"""Study 3 runs (T601 to T606): record the replay set, then measure against a served model.

    # T601: record the replay set from development companies (fake model offline)
    uv run python -m scripts.serving record --model fake --out data/serving/replay.jsonl
    uv run python -m scripts.serving record --model openai:http://127.0.0.1:8000/v1:<m>@<rev> \
        --snapshot data/snapshot/latest --questions study/questions.yaml \
        --study data/companies/companies.csv --out data/serving/replay.jsonl

    # T603 to T606: one measured setting per call, one record each
    uv run python -m scripts.serving replay --url http://127.0.0.1:8000/v1 --model <m> \
        --replay data/serving/replay.jsonl --shape mixed --concurrency 8 \
        --setting precision=fp16 --setting engine=vllm --hourly-price <public price>
    uv run python -m scripts.serving capacity ... --levels 1,2,4,8,16,32
    uv run python -m scripts.serving e2e --url ... --model <m>@<rev> --questions ... --arm V1

Fake and dry runs write to ``data/dryrun/records``; runs against a served model write to
``study/records/`` under ``serving-replay``, ``serving-capacity`` and ``serving-e2e``.
``--setting key=value`` names what is being compared (precision, engine, prefix caching,
constraint) and goes into the record's inputs.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from addsup.records import write_record
from addsup.service import Service
from addsup.serving import bench
from addsup.serving.replay import SHAPES, length_bucket, read, record, shape, write
from study.runner import make_model
from study.tasks import load_questions


def study_ciks(path: Path | None) -> set[int]:
    if path is None or not path.exists():
        return set()
    with path.open() as fh:
        return {int(r["cik"]) for r in csv.DictReader(fh)}


def settings(pairs: Sequence[str]) -> dict[str, str]:
    out = {}
    for p in pairs:
        k, sep, v = p.partition("=")
        if not sep or not k:
            raise SystemExit(f"--setting {p!r}: use key=value")
        out[k] = v
    return out


def records_dir(args: argparse.Namespace, offline: bool) -> Path:
    if args.records:
        return Path(args.records)
    return Path("data/dryrun/records" if offline else "study/records")


def common_inputs(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "model": args.model,
        "engine": args.engine,
        "settings": settings(args.setting),
        "hourly_price": args.hourly_price,
        "price_source": args.price_source,
        "gpu": bench.gpu_name(),
        "gpu_memory_mb": bench.gpu_memory_mb(),
    }


def cmd_record(args: argparse.Namespace) -> int:
    model = make_model(args.model)
    service = Service.load(args.snapshot)
    qs = load_questions(args.questions, dev=True)
    reqs = record(model, service, qs, args.arms.split(","), study_ciks(args.study))
    n = write(reqs, Path(args.out))
    sys.stdout.write(f"{n} requests from {len({r.company for r in reqs})} companies\n")
    return 0


def _select(args: argparse.Namespace) -> list[Any]:
    reqs = read(Path(args.replay))
    if args.bucket:
        reqs = [r for r in reqs if length_bucket(r) == args.bucket]
    if args.constrained_only:
        reqs = [r for r in reqs if r.constrained]
    reqs = shape(reqs, args.shape, rate=args.rate)
    return reqs[: args.limit] if args.limit else reqs


def _one(args: argparse.Namespace, reqs: list[Any], concurrency: int) -> dict[str, Any]:
    samples, wall = bench.replay(
        args.url,
        args.model,
        reqs,
        concurrency=concurrency,
        deadline_s=args.deadline,
        engine=args.engine,
        constraint=args.constraint,
        time_scale=args.time_scale,
    )
    s = bench.summarise(samples, wall)
    s["concurrency"] = concurrency
    s["cost_per_1000_good"] = bench.cost_per_1000(s["good_per_hour"], args.hourly_price)
    return s


def cmd_replay(args: argparse.Namespace) -> int:
    reqs = _select(args)
    s = _one(args, reqs, args.concurrency)
    inputs = {
        **common_inputs(args),
        "shape": args.shape,
        "bucket": args.bucket,
        "constraint": args.constraint,
    }
    path = write_record(records_dir(args, args.dry), "serving-replay", s, inputs=inputs)
    sys.stdout.write(f"{path}\n")
    return 0


def cmd_capacity(args: argparse.Namespace) -> int:
    points = []
    for bucket in args.buckets.split(","):
        args.bucket = bucket
        reqs = _select(args)
        for level in [int(x) for x in args.levels.split(",")]:
            p = _one(args, reqs, level)
            p["bucket"] = bucket
            points.append(p)
    knees = {
        b: bench.knee([p for p in points if p["bucket"] == b]) for b in args.buckets.split(",")
    }
    data = {"points": points, "knee": knees}
    inputs = {**common_inputs(args), "shape": args.shape, "levels": args.levels}
    path = write_record(records_dir(args, args.dry), "serving-capacity", data, inputs=inputs)
    sys.stdout.write(f"{path}\n")
    return 0


def cmd_e2e(args: argparse.Namespace) -> int:
    offline = args.model.startswith("fake")
    model = make_model(
        args.model if offline else f"openai:{args.url}:{args.model}"  # served model
    )
    service = Service.load(args.snapshot)
    qs = load_questions(args.questions, dev=True)
    forbidden = study_ciks(args.study)
    for q in qs:
        c = service.companies.resolve(q.company)
        if c is None or c.cik in forbidden:
            raise SystemExit(f"{q.company}: Study 3 uses development companies only")
    data = bench.end_to_end(
        model,
        service,
        qs[: args.limit] if args.limit else qs,
        arm=args.arm,
        concurrency=args.concurrency,
        deadline_s=args.deadline,
        cap=args.cap,
        hourly_price=args.hourly_price,
    )
    inputs = {**common_inputs(args), "snapshot": service.snapshot, "arm": args.arm}
    path = write_record(records_dir(args, offline or args.dry), "serving-e2e", data, inputs=inputs)
    sys.stdout.write(f"{path}\n")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("record")
    r.add_argument("--model", default="fake")
    r.add_argument("--snapshot", default="demo")
    r.add_argument("--questions", default=None)
    r.add_argument("--arms", default="V1,V6")
    r.add_argument("--study", type=Path, default=None, help="companies.csv of the study")
    r.add_argument("--out", default="data/serving/replay.jsonl")
    r.set_defaults(fn=cmd_record)

    def measured(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--url", required=True)
        sp.add_argument("--model", required=True)
        sp.add_argument("--engine", choices=bench.ENGINES, default="vllm")
        sp.add_argument("--deadline", type=float, default=120.0)
        sp.add_argument("--concurrency", type=int, default=1)
        sp.add_argument("--setting", action="append", default=[])
        sp.add_argument("--hourly-price", type=float, default=0.0)
        sp.add_argument("--price-source", default="")
        sp.add_argument("--records", default=None)
        sp.add_argument("--dry", action="store_true", help="write to data/dryrun/records")
        sp.add_argument("--limit", type=int, default=0)

    for name, fn in (("replay", cmd_replay), ("capacity", cmd_capacity)):
        sp = sub.add_parser(name)
        measured(sp)
        sp.add_argument("--replay", default="data/serving/replay.jsonl")
        sp.add_argument("--shape", choices=SHAPES, default="mixed")
        sp.add_argument("--rate", type=float, default=1.0, help="requests per second")
        sp.add_argument("--time-scale", type=float, default=1.0)
        sp.add_argument("--bucket", choices=("short", "medium", "long"), default=None)
        sp.add_argument("--constraint", choices=("free", "json", "grammar"), default=None)
        sp.add_argument("--constrained-only", action="store_true")
        sp.set_defaults(fn=fn)
        if name == "capacity":
            sp.add_argument("--levels", default="1,2,4,8,16,32")
            sp.add_argument("--buckets", default="short,medium,long")

    e = sub.add_parser("e2e")
    measured(e)
    e.add_argument("--snapshot", default="demo")
    e.add_argument("--questions", default=None)
    e.add_argument("--study", type=Path, default=None)
    e.add_argument("--arm", default="V1")
    e.add_argument("--cap", type=int, default=12_000)
    e.set_defaults(fn=cmd_e2e)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    rc: int = args.fn(args)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
