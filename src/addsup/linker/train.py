"""Training the linker (T503 to T505). No training runs here: this module builds the
examples (pure Python, tested) and holds the training entry points, which import torch,
transformers and sentence-transformers only when called (``pip install "addsup[train]"``
on the GPU machine; ``gpu/run.py`` tasks ``linker-*``).

T503. Bi-encoder (50 candidates) then cross-encoder, both from the public Ettin encoder.
Every positive gets hard negatives of seven kinds:

1. ``wrong_year``: right company and metric, another fiscal year.
2. ``same_value``: right number, another metric (a key of the same filing that shows the
   same digits).
3. ``basis``: first reported against restated (the same key, the other version).
4. ``scale``: thousands against millions (the same key at another scale).
5. ``quarter_year``: a quarter against the year, or the other way round.
6. ``similar_company``: the same key of another company with a similar name.
7. ``later_filing``: a key that only a later filing could show.

T504. Continued masked-language pretraining on filings text, yes or no; number-shape
tokens (``[N:dd.d]``), yes or no. Two by two, three seeds.

T505. A 17M encoder from scratch: a WordPiece tokenizer trained on filings text and a model
of the public 17M encoder's shape (its config, fresh weights), pretrained, then fine-tuned
like the others.
"""

from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from addsup.linker.baselines import describe
from addsup.linker.data import Item
from addsup.linker.rules import MASK, FactKey

KINDS = (
    "wrong_year",
    "same_value",
    "basis",
    "scale",
    "quarter_year",
    "similar_company",
    "later_filing",
)
SCALE_WORDS = {0: "", 3: "in thousands", 6: "in millions", 9: "in billions"}


def candidate_text(
    key: FactKey,
    scale: int | None = None,
    version: str | None = None,
    company: str | None = None,
) -> str:
    """What the encoders read for a candidate: the key in words, optionally with its scale,
    its version (first reported or restated) and its company."""
    parts = [describe(key)]
    if scale is not None and SCALE_WORDS.get(scale):
        parts.append(SCALE_WORDS[scale])
    if version:
        parts.append("as first reported" if version == "first" else "as restated later")
    if company:
        parts.append(f"of {company}")
    return ", ".join(parts)


def version_of(item: Item) -> str:
    """'first' when the filing is the one for the period's own fiscal year, else 'later'
    (a comparative figure repeated, possibly restated, in a later report)."""
    fy = int(re.search(r"FY(\d{4})", item.period).group(1))  # type: ignore[union-attr]
    return "first" if fy == item.fy else "later"


def _norm_digits(value: str) -> str:
    return re.sub(r"[^\d.]", "", value)


@dataclass(frozen=True)
class Negative:
    kind: str
    text: str


@dataclass(frozen=True)
class Example:
    anchor: str
    positive: str
    negatives: tuple[Negative, ...]
    item_id: str
    cik: int


@dataclass
class Index:
    """What the negatives are drawn from: every item, grouped."""

    by_doc: dict[str, list[Item]] = field(default_factory=lambda: defaultdict(list))
    by_cik_key: dict[tuple[int, FactKey], list[Item]] = field(
        default_factory=lambda: defaultdict(list)
    )
    by_key: dict[FactKey, set[int]] = field(default_factory=lambda: defaultdict(set))
    keys_by_cik: dict[int, set[FactKey]] = field(default_factory=lambda: defaultdict(set))
    max_fy: dict[int, int] = field(default_factory=dict)

    @classmethod
    def build(cls, items: Iterable[Item]) -> Index:
        ix = cls()
        for it in items:
            ix.by_doc[it.accn].append(it)
            ix.by_cik_key[(it.cik, it.key())].append(it)
            ix.by_key[it.key()].add(it.cik)
            ix.keys_by_cik[it.cik].add(it.key())
            ix.max_fy[it.cik] = max(ix.max_fy.get(it.cik, 0), it.fy)
        return ix


def _period_fy(period: str) -> int:
    m = re.search(r"FY(\d{4})", period)
    return int(m.group(1)) if m else 0


def hard_negatives(
    item: Item,
    ix: Index,
    names: Mapping[int, str] | None = None,
    per_kind: int = 2,
    rng: random.Random | None = None,
) -> list[Negative]:
    rng = rng or random.Random(0)
    gold = item.key()
    version = version_of(item)
    names = names or {}
    own_keys = sorted(ix.keys_by_cik[item.cik], key=lambda k: (k.tag, k.period, k.unit))
    visible = [k for k in own_keys if _period_fy(k.period) <= item.fy]
    out: dict[str, list[str]] = defaultdict(list)

    def add(kind: str, text: str) -> None:
        if text not in out[kind] and text != candidate_text(gold, item.scale, version):
            out[kind].append(text)

    for k in visible:
        if k.tag == gold.tag and k.unit == gold.unit and k.period != gold.period:
            if ("Q" in k.period) == ("Q" in gold.period):
                add("wrong_year", candidate_text(k, item.scale, version))
            elif _period_fy(k.period) == _period_fy(gold.period):
                add("quarter_year", candidate_text(k, item.scale, version))
    digits = _norm_digits(item.value)
    for other in ix.by_doc[item.accn]:
        if other.key() != gold and _norm_digits(other.value) == digits:
            add("same_value", candidate_text(other.key(), item.scale, version))
    add("basis", candidate_text(gold, item.scale, "later" if version == "first" else "first"))
    for s in (3, 6, 9):
        if s != item.scale:
            add("scale", candidate_text(gold, s, version))
    name = names.get(item.cik)
    if name:
        others = [c for c in ix.by_key[gold] if c != item.cik and c in names]
        others.sort(key=lambda c: -SequenceMatcher(None, name.lower(), names[c].lower()).ratio())
        for c in others[:per_kind]:
            add("similar_company", candidate_text(gold, item.scale, version, names[c]))
    for k in own_keys:
        if _period_fy(k.period) > item.fy:
            add("later_filing", candidate_text(k, item.scale, version))
    result = []
    for kind in KINDS:
        pool = out.get(kind, [])
        rng.shuffle(pool)
        result += [Negative(kind, t) for t in pool[:per_kind]]
    return result


def number_shape(text: str) -> str:
    """Numbers as shape tokens, for the number-shape variant: '1,234.5' -> '[N:d,ddd.d]'.
    The mask stays as it is."""

    def shape(m: re.Match[str]) -> str:
        return "[N:" + re.sub(r"\d", "d", m.group(0)) + "]"

    parts = text.split(MASK)
    return MASK.join(re.sub(r"\d[\d,]*(?:\.\d+)?", shape, p) for p in parts)


def shape_tokens(texts: Iterable[str]) -> list[str]:
    """The distinct shape tokens in a corpus, to add to a tokenizer."""
    return sorted({t for x in texts for t in re.findall(r"\[N:[d,.]+\]", x)})


def examples(
    items: Iterable[Item],
    index: Index,
    names: Mapping[int, str] | None = None,
    shapes: bool = False,
    seed: int = 0,
) -> Iterator[Example]:
    rng = random.Random(seed)
    for it in items:
        anchor = number_shape(it.text) if shapes else it.text
        yield Example(
            anchor=anchor,
            positive=candidate_text(it.key(), it.scale, version_of(it)),
            negatives=tuple(hard_negatives(it, index, names, rng=rng)),
            item_id=it.id,
            cik=it.cik,
        )


def mlm_corpus(items: Iterable[Item], shapes: bool = False) -> Iterator[str]:
    """Text for continued pretraining: each distinct block once, with its number restored."""
    seen: set[str] = set()
    for it in items:
        text = it.text.replace(MASK, it.value, 1)
        if shapes:
            text = number_shape(text)
        if text not in seen:
            seen.add(text)
            yield text


@dataclass
class TrainConfig:
    """One registered run. ``base`` is a Hub id pinned by ``revision``; ``from_scratch``
    takes the base's config only (T505)."""

    base: str
    revision: str
    out: str
    seed: int = 0
    shapes: bool = False
    continued_pretraining: bool = False
    from_scratch: bool = False
    epochs: int = 1
    batch_size: int = 64
    lr: float = 5e-5
    max_length: int = 192
    trackio_project: str | None = "addsup-linker"
    extra: dict[str, Any] = field(default_factory=dict)

    def name(self) -> str:
        bits = [self.base.split("/")[-1], f"s{self.seed}"]
        bits += ["cpt"] if self.continued_pretraining else []
        bits += ["shape"] if self.shapes else []
        bits += ["scratch"] if self.from_scratch else []
        return "-".join(bits)

    def dump(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=1))


def grid(base: str, revision: str, out: str, seeds: Sequence[int] = (0, 1, 2)) -> list[TrainConfig]:
    """The registered 2 x 2 x 3 grid of T504."""
    return [
        TrainConfig(
            base,
            revision,
            f"{out}/{c}{s}{seed}",
            seed=seed,
            shapes=s == "S",
            continued_pretraining=c == "C",
        )
        for c in ("-", "C")
        for s in ("-", "S")
        for seed in seeds
    ]


# -- entry points (GPU machine) -----------------------------------------------------------


def train_tokenizer(corpus: Iterable[str], vocab_size: int, out: Path) -> Any:
    """T505: a WordPiece tokenizer on filings text."""
    from tokenizers import Tokenizer, models, normalizers, pre_tokenizers, trainers

    tok = Tokenizer(models.WordPiece(unk_token="[UNK]"))
    tok.normalizer = normalizers.BertNormalizer(lowercase=False)
    tok.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
    specials = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", MASK]
    trainer = trainers.WordPieceTrainer(vocab_size=vocab_size, special_tokens=specials)
    tok.train_from_iterator(corpus, trainer)
    out.mkdir(parents=True, exist_ok=True)
    tok.save(str(out / "tokenizer.json"))
    return tok


def pretrain_mlm(cfg: TrainConfig, corpus: Sequence[str]) -> str:
    """T504/T505: masked-language pretraining; returns the directory of the model."""
    from datasets import Dataset
    from transformers import (
        AutoConfig,
        AutoModelForMaskedLM,
        AutoTokenizer,
        DataCollatorForLanguageModeling,
        Trainer,
        TrainingArguments,
    )

    tok = AutoTokenizer.from_pretrained(cfg.base, revision=cfg.revision)
    if cfg.shapes:
        tok.add_tokens(shape_tokens(corpus))
    if cfg.from_scratch:
        conf = AutoConfig.from_pretrained(cfg.base, revision=cfg.revision)
        conf.vocab_size = len(tok)
        model = AutoModelForMaskedLM.from_config(conf)
    else:
        model = AutoModelForMaskedLM.from_pretrained(cfg.base, revision=cfg.revision)
        model.resize_token_embeddings(len(tok))
    ds = Dataset.from_dict({"text": list(corpus)}).map(
        lambda b: tok(b["text"], truncation=True, max_length=cfg.max_length),
        batched=True,
        remove_columns=["text"],
    )
    out = f"{cfg.out}/mlm"
    args = TrainingArguments(
        out,
        per_device_train_batch_size=cfg.batch_size,
        num_train_epochs=cfg.epochs,
        learning_rate=cfg.lr,
        seed=cfg.seed,
        fp16=True,
        save_strategy="no",
        report_to=["trackio"] if cfg.trackio_project else [],
        run_name=f"mlm-{cfg.name()}",
    )
    Trainer(
        model=model,
        args=args,
        train_dataset=ds,
        data_collator=DataCollatorForLanguageModeling(tok, mlm_probability=0.15),
    ).train()
    model.save_pretrained(out)
    tok.save_pretrained(out)
    return out


def train_biencoder(cfg: TrainConfig, train: Sequence[Example], start: str | None = None) -> str:
    """T503: bi-encoder with in-batch and hard negatives (MultipleNegativesRankingLoss)."""
    from datasets import Dataset
    from sentence_transformers import (
        SentenceTransformer,
        SentenceTransformerTrainer,
        SentenceTransformerTrainingArguments,
    )
    from sentence_transformers.sentence_transformer import losses

    model = SentenceTransformer(start or cfg.base, revision=None if start else cfg.revision)
    model.max_seq_length = cfg.max_length
    n_neg = min((len(e.negatives) for e in train), default=0)
    cols: dict[str, list[str]] = {"anchor": [], "positive": []}
    for i in range(n_neg):
        cols[f"negative_{i}"] = []
    for e in train:
        cols["anchor"].append(e.anchor)
        cols["positive"].append(e.positive)
        for i in range(n_neg):
            cols[f"negative_{i}"].append(e.negatives[i].text)
    args = SentenceTransformerTrainingArguments(
        f"{cfg.out}/bi",
        per_device_train_batch_size=cfg.batch_size,
        num_train_epochs=cfg.epochs,
        learning_rate=cfg.lr,
        seed=cfg.seed,
        fp16=True,
        save_strategy="no",
        report_to=["trackio"] if cfg.trackio_project else [],
        run_name=f"bi-{cfg.name()}",
    )
    SentenceTransformerTrainer(
        model=model,
        args=args,
        train_dataset=Dataset.from_dict(cols),
        loss=losses.MultipleNegativesRankingLoss(model),
    ).train()
    model.save(f"{cfg.out}/bi")
    return f"{cfg.out}/bi"


def cross_pairs(train: Sequence[Example]) -> tuple[list[tuple[str, str]], list[float]]:
    pairs: list[tuple[str, str]] = []
    labels: list[float] = []
    for e in train:
        pairs.append((e.anchor, e.positive))
        labels.append(1.0)
        for n in e.negatives:
            pairs.append((e.anchor, n.text))
            labels.append(0.0)
    return pairs, labels


def train_crossencoder(cfg: TrainConfig, train: Sequence[Example], start: str | None = None) -> str:
    """T503: cross-encoder on the positive and its hard negatives (binary cross-entropy)."""
    from datasets import Dataset
    from sentence_transformers.cross_encoder import (
        CrossEncoder,
        CrossEncoderTrainer,
        CrossEncoderTrainingArguments,
        losses,
    )

    model = CrossEncoder(
        start or cfg.base,
        revision=None if start else cfg.revision,
        num_labels=1,
        max_length=cfg.max_length,
    )
    pairs, labels = cross_pairs(train)
    ds = Dataset.from_dict(
        {"query": [p[0] for p in pairs], "doc": [p[1] for p in pairs], "label": labels}
    )
    args = CrossEncoderTrainingArguments(
        f"{cfg.out}/cross",
        per_device_train_batch_size=cfg.batch_size,
        num_train_epochs=cfg.epochs,
        learning_rate=cfg.lr,
        seed=cfg.seed,
        fp16=True,
        save_strategy="no",
        report_to=["trackio"] if cfg.trackio_project else [],
        run_name=f"cross-{cfg.name()}",
    )
    CrossEncoderTrainer(
        model=model, args=args, train_dataset=ds, loss=losses.BinaryCrossEntropyLoss(model)
    ).train()
    model.save(f"{cfg.out}/cross")
    return f"{cfg.out}/cross"
