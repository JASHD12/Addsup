"""Token cap per answer and the content-addressed cache (T201).

The cap counts input and output tokens of every model call made for one answer, by every
agent of an arm. A call is given at most the tokens that are left as ``max_tokens``; once
nothing is left, the next call raises :class:`BudgetExceeded` and the arm ends the answer
as ``over_cap``. Cache hits are charged like fresh calls, so the cache never changes
whether an answer fits the cap.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from addsup.analyst.gateway import (
    Completion,
    Message,
    Model,
    Params,
    ToolSpec,
    approx_tokens,
    messages_text,
)


class BudgetExceeded(RuntimeError):
    def __init__(self, cap: int, spent: int):
        super().__init__(f"token cap of {cap} reached ({spent} spent)")
        self.cap = cap
        self.spent = spent


@dataclass
class Budget:
    cap: int
    spent: int = 0
    calls: int = 0

    @property
    def left(self) -> int:
        return max(0, self.cap - self.spent)

    def charge(self, tokens: int) -> None:
        self.spent += tokens
        self.calls += 1


@dataclass
class MeteredModel:
    """Applies one :class:`Budget` to every call of the wrapped model."""

    inner: Model
    budget: Budget

    @property
    def name(self) -> str:
        return self.inner.name

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        prompt = approx_tokens(messages_text(messages)) + sum(
            approx_tokens(json.dumps(t.parameters)) for t in tools
        )
        room = self.budget.left - prompt
        if room <= 0:
            raise BudgetExceeded(self.budget.cap, self.budget.spent)
        cap = room if params.max_tokens is None else min(room, params.max_tokens)
        out = self.inner.complete(messages, tools, params.model_copy(update={"max_tokens": cap}))
        used = out.usage.total or (prompt + approx_tokens(messages_text([out.message])))
        self.budget.charge(used)
        return out


def cache_key(
    model: str, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
) -> str:
    payload = {
        "model": model,
        "messages": [m.model_dump(mode="json") for m in messages],
        "tools": [t.model_dump(mode="json") for t in tools],
        "params": params.model_dump(mode="json"),
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


@dataclass
class CachedModel:
    """A file cache keyed by the SHA-256 of model, messages, tools and parameters."""

    inner: Model
    root: Path
    hits: int = 0
    misses: int = 0
    _mem: dict[str, Completion] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return self.inner.name

    def path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        key = cache_key(self.name, messages, tools, params)
        p = self.path(key)
        if key in self._mem:
            self.hits += 1
            return self._mem[key].model_copy(update={"cached": True})
        if p.exists():
            self.hits += 1
            out = Completion.model_validate_json(p.read_text(encoding="utf-8"))
            self._mem[key] = out
            return out.model_copy(update={"cached": True})
        self.misses += 1
        out = self.inner.complete(messages, tools, params)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(out.model_dump_json(), encoding="utf-8")
        tmp.replace(p)
        self._mem[key] = out
        return out
