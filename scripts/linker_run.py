"""T503 to T508: train, evaluate and decide the linker.

    uv run python -m scripts.linker_run train --data data/linker --out runs/x \
        --base jhu-clsp/ettin-encoder-68m --revision <rev> [--seed 0 --shapes --cpt --scratch]
    uv run python -m scripts.linker_run evaluate --data data/linker \
        --ranker rules --ranker bm25 --ranker embedding:<id>@<rev> --ranker cross:<id>@<rev> \
        --ranker llm:<model spec> --ranker linker:runs/x [--records study/records]
    uv run python -m scripts.linker_run export --model runs/x --out runs/x/onnx
    uv run python -m scripts.linker_run latency --data data/linker --onnx runs/x/onnx
    uv run python -m scripts.linker_run decide --eval <linker-eval record> \
        --latency <linker-latency record> [--records study/records]

Training runs on the GPU (``gpu/run.py linker``); everything writes records, and the
decision reads only records.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from addsup.linker.baselines import (
    BM25Ranker,
    CrossEncoderRanker,
    EmbeddingRanker,
    LLMChooser,
    Ranker,
    RulesRanker,
)
from addsup.linker.data import Item, read_jsonl
from addsup.linker.evaluate import (
    Result,
    accuracy_at,
    candidate_pools,
    conformal_threshold,
    decide,
    evaluate,
    paired_difference,
)
from addsup.records import read_record, write_record

SPLITS = ("test_companies", "test_years")
BASELINES = ("rules", "bm25", "embedding", "cross-encoder", "llm-chooser")


def make_ranker(spec: str) -> Ranker:
    kind, _, rest = spec.partition(":")
    if kind == "rules":
        return RulesRanker()
    if kind == "bm25":
        return BM25Ranker()
    if kind in ("embedding", "cross"):
        name, _, rev = rest.partition("@")
        if not rev:
            raise SystemExit(f"{spec}: pin a revision (name@revision)")
        return EmbeddingRanker(name, rev) if kind == "embedding" else CrossEncoderRanker(name, rev)
    if kind == "llm":
        from study.runner import make_model

        return LLMChooser(make_model(rest))
    if kind == "linker":
        from addsup.linker.model import TwoStageRanker

        conf = json.loads((Path(rest) / "config.json").read_text())
        return TwoStageRanker(
            f"{rest}/bi",
            f"{rest}/cross",
            shapes=conf.get("shapes", False),
            name=f"linker:{Path(rest).name}",
        )
    if kind == "onnx":
        from addsup.linker.model import OnnxCrossRanker

        return OnnxCrossRanker(rest)
    raise SystemExit(f"unknown ranker {spec}")


def load(data: Path) -> dict[str, list[Item]]:
    return {s: list(read_jsonl(data / f"{s}.jsonl")) for s in ("train", *SPLITS)}


def cmd_train(args: argparse.Namespace) -> dict[str, Any]:
    from addsup.linker.train import (
        Index,
        TrainConfig,
        examples,
        mlm_corpus,
        pretrain_mlm,
        train_biencoder,
        train_crossencoder,
    )

    sets = load(args.data)
    cfg = TrainConfig(
        args.base,
        args.revision,
        args.out,
        seed=args.seed,
        shapes=args.shapes,
        continued_pretraining=args.cpt,
        from_scratch=args.scratch,
        epochs=args.epochs,
    )
    cfg.dump(Path(args.out) / "config.json")
    start = None
    if cfg.continued_pretraining or cfg.from_scratch:
        start = pretrain_mlm(cfg, list(mlm_corpus(sets["train"], cfg.shapes)))
    exs = list(
        examples(sets["train"], Index.build(sets["train"]), shapes=cfg.shapes, seed=cfg.seed)
    )
    bi = train_biencoder(cfg, exs, start)
    cross = train_crossencoder(cfg, exs, start)
    return {"config": cfg.name(), "examples": len(exs), "bi": bi, "cross": cross}


def cmd_evaluate(args: argparse.Namespace) -> dict[str, Any]:
    sets = load(args.data)
    pools = candidate_pools([i for s in sets.values() for i in s])
    results: dict[str, dict[str, Result]] = {}
    for spec in args.ranker:
        r = make_ranker(spec)
        results[r.name] = {s: evaluate(r, sets[s], pools, s) for s in SPLITS}
    out: dict[str, Any] = {
        "results": {n: {s: res.summary() for s, res in by.items()} for n, by in results.items()},
    }
    base = [n for n in results if n in BASELINES]
    trained = [n for n in results if n not in BASELINES]
    if base and trained:
        key = "test_companies"
        best_b = max(base, key=lambda n: results[n][key].top1)
        best_m = max(trained, key=lambda n: results[n][key].top1)
        diff = paired_difference(results[best_m][key], results[best_b][key], sets[key])
        # Conformal threshold: calibrated on the year test, applied to unseen companies.
        cal = results[best_m]["test_years"].per_item
        t = conformal_threshold(
            [x["margin"] for x in cal], [x["rank"] == 0 for x in cal], alpha=args.alpha
        )
        test = results[best_m][key].per_item
        out.update(
            {
                "best_baseline": best_b,
                "best_model": best_m,
                "difference": list(diff),
                "conformal": accuracy_at(
                    [x["margin"] for x in test], [x["rank"] == 0 for x in test], t
                )
                | {"alpha": args.alpha},
                "metrics": {
                    "top1_unseen_companies": results[best_m][key].top1,
                    "top1_later_years": results[best_m]["test_years"].top1,
                },
            }
        )
    if args.base_model:
        out["base_model"], out["base_revision"] = args.base_model.split("@")
    if args.records:
        out["record"] = str(
            write_record(
                args.records,
                "linker-eval",
                out,
                inputs={"data": str(args.data), "rankers": args.ranker},
            )
        )
    return out


def cmd_latency(args: argparse.Namespace) -> dict[str, Any]:
    sets = load(args.data)
    items = sets["test_companies"][: args.n]
    pools = candidate_pools([i for s in sets.values() for i in s])
    res = evaluate(make_ranker(f"onnx:{args.onnx}"), items, pools, "latency")
    out = {"n": res.n, "p50_ms": res.p50_ms, "p95_ms": res.p95_ms, "threads": 2}
    if args.records:
        write_record(args.records, "linker-latency", out, inputs={"onnx": str(args.onnx)})
    return out


def cmd_decide(args: argparse.Namespace) -> dict[str, Any]:
    ev = read_record(args.eval)["data"]
    lat = read_record(args.latency)["data"]
    key = "test_companies"
    m = ev["results"][ev["best_model"]][key]
    b = ev["results"][ev["best_baseline"]][key]
    diff = (float(ev["difference"][0]), float(ev["difference"][1]), float(ev["difference"][2]))
    out = decide(Result(**m), Result(**b), diff, float(lat["p95_ms"]))
    out["model"], out["baseline"] = ev["best_model"], ev["best_baseline"]
    out["eval_record"], out["latency_record"] = str(args.eval), str(args.latency)
    if args.records:
        write_record(args.records, "linker-decision", out)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--data", type=Path, required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--base", required=True)
    t.add_argument("--revision", required=True)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--epochs", type=int, default=1)
    t.add_argument("--shapes", action="store_true")
    t.add_argument("--cpt", action="store_true")
    t.add_argument("--scratch", action="store_true")
    e = sub.add_parser("evaluate")
    e.add_argument("--data", type=Path, required=True)
    e.add_argument("--ranker", action="append", required=True)
    e.add_argument("--alpha", type=float, default=0.05)
    e.add_argument("--base-model", default="", help="id@revision, for the model card")
    e.add_argument("--records", type=Path, default=None)
    x = sub.add_parser("export")
    x.add_argument("--model", required=True)
    x.add_argument("--out", required=True)
    la = sub.add_parser("latency")
    la.add_argument("--data", type=Path, required=True)
    la.add_argument("--onnx", required=True)
    la.add_argument("--n", type=int, default=500)
    la.add_argument("--records", type=Path, default=None)
    d = sub.add_parser("decide")
    d.add_argument("--eval", type=Path, required=True)
    d.add_argument("--latency", type=Path, required=True)
    d.add_argument("--records", type=Path, default=None)
    args = p.parse_args(argv)
    if args.cmd == "export":
        from addsup.linker.model import export_onnx

        out: dict[str, Any] = {"onnx": export_onnx(f"{args.model}/cross", args.out)}
    else:
        out = {
            "train": cmd_train,
            "evaluate": cmd_evaluate,
            "latency": cmd_latency,
            "decide": cmd_decide,
        }[args.cmd](args)
    json.dump(out, sys.stdout, indent=1, default=str)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
