"""The trained linker at work (T507, T508): two-stage ranking, 8-bit ONNX export, and the
tie-breaker for free text behind a conformal threshold.

The tie-breaker only touches numbers the rules left unbound, and only when the linker's
margin clears the threshold chosen on calibration data; the checker, which has no trained
part, still decides every verdict, and the report says which claims the linker bound.
It is used only if the registered win rule said so (T508).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from addsup.facts.concepts import metric_for_tag
from addsup.linker.baselines import Ranker
from addsup.linker.rules import MASK, FactKey, visible_keys
from addsup.linker.train import candidate_text, number_shape
from addsup.verify.claims import Claim, ClaimUnit, Kind, Span
from addsup.verify.extract import NumberMention

if TYPE_CHECKING:
    from addsup.service import Service

VARIANTS: tuple[tuple[int | None, str | None], ...] = tuple(
    (s, v) for s in (None, 3, 6, 9) for v in (None, "first", "later")
)


def variant_texts(key: FactKey) -> list[str]:
    """At inference the scale and the version are unknown: a key scores as its best
    variant, matching how training texts were written."""
    return [candidate_text(key, s, v) for s, v in VARIANTS]


@dataclass
class TwoStageRanker:
    """Bi-encoder keeps ``k`` keys; the cross-encoder ranks them. Keys outside the top ``k``
    keep their bi-encoder order below every cross-encoder score."""

    bi_dir: str
    cross_dir: str
    k: int = 50
    shapes: bool = False
    name: str = "linker"
    _bi: Any = None
    _cross: Any = None

    def _load(self) -> None:
        if self._bi is None:
            from sentence_transformers import CrossEncoder, SentenceTransformer

            self._bi = SentenceTransformer(self.bi_dir)
            self._cross = CrossEncoder(self.cross_dir)

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]:
        self._load()
        query = number_shape(text) if self.shapes else text
        texts = [variant_texts(k) for k in keys]
        flat = [t for ts in texts for t in ts]
        q = self._bi.encode([query], normalize_embeddings=True)[0]
        d = self._bi.encode(flat, normalize_embeddings=True)
        sims = d @ q
        n = len(VARIANTS)
        first = [float(max(sims[i * n : (i + 1) * n])) for i in range(len(keys))]
        top = sorted(range(len(keys)), key=lambda i: -first[i])[: self.k]
        pairs = [(query, t) for i in top for t in texts[i]]
        cross = self._cross.predict(pairs) if pairs else []
        out = [first[i] - 1000.0 for i in range(len(keys))]
        for j, i in enumerate(top):
            out[i] = float(max(cross[j * n : (j + 1) * n]))
        return out


@dataclass
class OnnxCrossRanker:
    """The exported cross-encoder (8-bit ONNX) on CPU with two threads, as the win rule
    measures it. Ranks the keys of the first stage (BM25 here: no second model on CPU)."""

    model_dir: str
    threads: int = 2
    name: str = "linker-onnx"
    _session: Any = None
    _tok: Any = None

    def _load(self) -> None:
        if self._session is None:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = self.threads
            opts.inter_op_num_threads = 1
            path = Path(self.model_dir)
            onnx = next(iter(sorted(path.glob("**/*qint8*.onnx"))), path / "onnx" / "model.onnx")
            self._session = ort.InferenceSession(str(onnx), opts)
            self._tok = Tokenizer.from_file(str(path / "tokenizer.json"))

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]:
        import numpy as np

        self._load()
        out = []
        for k in keys:
            best = -1e9
            enc = self._tok.encode_batch([(text, t) for t in variant_texts(k)])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            names = {i.name for i in self._session.get_inputs()}
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in names:
                feed["token_type_ids"] = np.array([e.type_ids for e in enc], dtype=np.int64)
            logits = self._session.run(None, feed)[0]
            best = max(best, float(logits.max()))
            out.append(best)
        return out


def export_onnx(cross_dir: str, out: str) -> str:
    """T508: the cross-encoder as ONNX with dynamic 8-bit weights (sentence-transformers
    6.3 backend functions); the file is ``onnx/model_qint8_avx2.onnx`` under ``out``."""
    from sentence_transformers import CrossEncoder, export_dynamic_quantized_onnx_model

    model = CrossEncoder(cross_dir, backend="onnx")
    model.save(out)
    export_dynamic_quantized_onnx_model(model, "avx2", out)
    return out


@dataclass
class TieBreaker:
    ranker: Ranker
    threshold: float
    linked: list[str] = field(default_factory=list)

    def link(
        self,
        service: Service,
        text: str,
        unbound: Sequence[NumberMention],
        company: str | None,
        as_of: datetime | None,
    ) -> tuple[list[Claim], list[NumberMention]]:
        """Bind unbound numbers whose top key clears the threshold; the rest stay unbound."""
        if company is None or not unbound:
            return [], list(unbound)
        c = service.companies.resolve(company)
        if c is None:
            return [], list(unbound)
        keys = list(visible_keys(service, c.cik, as_of))
        claims: list[Claim] = []
        rest: list[NumberMention] = []
        for n in unbound:
            if n.percent or not keys:
                rest.append(n)
                continue
            masked = text[: n.start] + MASK + text[n.end :]
            scores = self.ranker.scores(masked, keys)
            order = sorted(range(len(keys)), key=lambda i: -scores[i])
            margin = scores[order[0]] - (scores[order[1]] if len(order) > 1 else -1e9)
            key = keys[order[0]]
            metric = metric_for_tag(key.tag)
            if margin < self.threshold or metric is None:
                rest.append(n)
                continue
            value = -n.value if n.negative and n.value > 0 else n.value
            claims.append(
                Claim(
                    company=c.ticker,
                    metric=metric.name,
                    period=key.period,
                    value=value,
                    value_text=n.digits,
                    unit=ClaimUnit(key.unit),
                    scale=n.scale,
                    kind=Kind.LEVEL,
                    span=Span(start=n.start, end=n.end, text=n.text),
                )
            )
            self.linked.append(n.text)
        return claims, rest
