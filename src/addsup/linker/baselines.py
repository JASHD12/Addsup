"""The five baselines of Study 2 (T502), behind one interface.

A ranker scores every candidate fact key for a masked text; higher is better. The trained
linker (T503) implements the same interface, so one evaluation serves all.

1. ``RulesRanker``: the checker's own rules (``addsup.linker.rules``).
2. ``BM25Ranker``: BM25 between the text and a description of each key (own code).
3. ``EmbeddingRanker``: a public sentence-embedding model (sentence-transformers).
4. ``CrossEncoderRanker``: a public cross-encoder (sentence-transformers).
5. ``LLMChooser``: the Study 1 model choosing among the top 20 candidates of BM25.

3 and 4 import ``sentence_transformers`` only when built, so the package does not need it.
Model names and revisions are fixed in the registration (``study/prereg/study2.md``).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from addsup.analyst.gateway import Message, Model, Params
from addsup.facts.concepts import metric_for_tag
from addsup.linker.rules import MASK, FactKey, score_key


class Ranker(Protocol):
    name: str

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]: ...


def describe(key: FactKey) -> str:
    """A key as words: metric label, the tag split at capitals, period, unit."""
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key.tag)
    m = metric_for_tag(key.tag)
    label = f"{m.label} " if m else ""
    unit = {"USD/shares": "dollars per share", "USD": "dollars", "shares": "shares"}.get(
        key.unit, key.unit
    )
    period = key.period.replace("FY", "fiscal year ").replace("Q", "quarter ")
    return f"{label}{words} {period} {unit}"


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z]+|\d{4}", text.lower()) if t not in _STOP]


_STOP = frozenset(
    [
        "the",
        "a",
        "an",
        "of",
        "and",
        "or",
        "in",
        "for",
        "to",
        "was",
        "were",
        "is",
        "are",
        "by",
        "from",
        "on",
        "at",
        "as",
        "with",
    ]
)


@dataclass
class RulesRanker:
    name: str = "rules"

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]:
        return [score_key(text, k) for k in keys]


@dataclass
class BM25Ranker:
    name: str = "bm25"
    k1: float = 1.2
    b: float = 0.75

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]:
        docs = [_tokens(describe(k)) for k in keys]
        if not docs:
            return []
        n = len(docs)
        avg = sum(len(d) for d in docs) / n or 1.0
        df: Counter[str] = Counter(t for d in docs for t in set(d))
        query = _tokens(text.replace(MASK, " "))
        out = []
        for d in docs:
            tf = Counter(d)
            s = 0.0
            for q in query:
                if q not in tf:
                    continue
                idf = math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5))
                f = tf[q]
                s += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / avg))
            out.append(s)
        return out


@dataclass
class EmbeddingRanker:
    model_name: str
    revision: str
    name: str = "embedding"
    _model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, revision=self.revision)
        return self._model

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]:
        model = self._load()
        q = model.encode([text], normalize_embeddings=True)
        d = model.encode([describe(k) for k in keys], normalize_embeddings=True)
        return [float(x) for x in (d @ q[0])]


@dataclass
class CrossEncoderRanker:
    model_name: str
    revision: str
    name: str = "cross-encoder"
    _model: Any = None

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]:
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name, revision=self.revision)
        return [float(s) for s in self._model.predict([(text, describe(k)) for k in keys])]


CHOOSER_PROMPT = """You link a number in a company report to the fact it states.
The number is replaced by [NUM]. Answer with the number of the one candidate that [NUM]
states, and nothing else."""


@dataclass
class LLMChooser:
    """The Study 1 model picks one of the top ``k`` keys of a first-stage ranker; the pick
    scores 1, the rest keep their first-stage order below it."""

    model: Model
    k: int = 20
    first: Ranker = field(default_factory=BM25Ranker)
    name: str = "llm-chooser"

    def scores(self, text: str, keys: Sequence[FactKey]) -> list[float]:
        base = self.first.scores(text, keys)
        order = sorted(range(len(keys)), key=lambda i: -base[i])[: self.k]
        listing = "\n".join(f"{j + 1}. {describe(keys[i])}" for j, i in enumerate(order))
        out = self.model.complete(
            [
                Message(role="system", content=CHOOSER_PROMPT),
                Message(role="user", content=f"Text: {text}\n\nCandidates:\n{listing}"),
            ],
            [],
            Params(temperature=0.0, max_tokens=8),
        )
        m = re.search(r"\d+", out.message.content)
        pick = int(m.group()) - 1 if m else -1
        ranks = {i: r for r, i in enumerate(order)}
        scores = [-1.0 - ranks.get(i, len(keys)) for i in range(len(keys))]
        if 0 <= pick < len(order):
            scores[order[pick]] = 1.0
        return scores


def rank(ranker: Ranker, text: str, keys: Sequence[FactKey]) -> list[tuple[FactKey, float]]:
    s = ranker.scores(text, keys)
    return sorted(zip(keys, s, strict=True), key=lambda kv: (-kv[1], kv[0].tag, kv[0].period))
