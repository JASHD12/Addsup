"""One model protocol for every arm (T201).

An arm never talks to a provider directly; it calls :class:`Model.complete` with chat
messages and tool specs. Adapters:

- :class:`OpenAICompatible`: any ``/v1/chat/completions`` endpoint (vLLM, llama.cpp
  server). Thinking is switched with ``chat_template_kwargs``; a grammar goes into
  ``structured_outputs``. Calls cost nothing when the endpoint is our own free GPU run.
- :class:`InspectModel`: a model from Inspect AI (``inspect_ai.model.get_model``), so that
  the study harness and the arms share one model object.
- :class:`addsup.analyst.fake.FakeModel`: deterministic, offline, for tests and dry runs.

Wrappers in :mod:`addsup.analyst.budget` add the token cap and the content-addressed cache.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

import httpx
from pydantic import BaseModel, ConfigDict, Field

Role = Literal["system", "user", "assistant", "tool"]


class ToolCall(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    model_config = ConfigDict(frozen=True)

    role: Role
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


class ToolSpec(BaseModel):
    """A function tool as the chat APIs describe it (JSON schema for the arguments)."""

    model_config = ConfigDict(frozen=True)

    name: str
    description: str
    parameters: dict[str, Any]
    title: str | None = None
    read_only: bool = True

    def openai(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


class Completion(BaseModel):
    message: Message
    usage: Usage = Field(default_factory=Usage)
    finish_reason: str = "stop"
    model: str = ""
    cached: bool = False


class Params(BaseModel):
    """Everything besides the messages that decides a completion."""

    model_config = ConfigDict(frozen=True)

    temperature: float = 0.0
    max_tokens: int | None = None
    seed: int | None = None
    thinking: bool = False
    grammar: str | None = None
    json_schema: dict[str, Any] | None = None


@runtime_checkable
class Model(Protocol):
    @property
    def name(self) -> str: ...

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion: ...


def approx_tokens(text: str) -> int:
    """A rough count (4 characters a token) for models that report no usage."""
    return max(1, (len(text) + 3) // 4) if text else 0


def messages_text(messages: Sequence[Message]) -> str:
    parts = []
    for m in messages:
        parts.append(m.content)
        parts.extend(json.dumps(c.arguments, sort_keys=True) for c in m.tool_calls)
    return "\n".join(parts)


class ModelError(RuntimeError):
    pass


# OpenAI-compatible endpoint


def to_openai(messages: Sequence[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        d: dict[str, Any] = {"role": m.role, "content": m.content}
        if m.tool_calls:
            d["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                }
                for c in m.tool_calls
            ]
        if m.tool_call_id is not None:
            d["tool_call_id"] = m.tool_call_id
        if m.name is not None and m.role == "tool":
            d["name"] = m.name
        out.append(d)
    return out


def from_openai(data: dict[str, Any], model: str) -> Completion:
    try:
        choice = data["choices"][0]
        msg = choice["message"]
    except (KeyError, IndexError, TypeError) as e:
        raise ModelError(f"malformed response: {e}") from e
    calls: list[ToolCall] = []
    for c in msg.get("tool_calls") or []:
        raw = c["function"].get("arguments") or "{}"
        try:
            args = json.loads(raw) if isinstance(raw, str) else dict(raw)
        except json.JSONDecodeError:
            args = {"_unparsed": raw}
        calls.append(
            ToolCall(
                id=c.get("id") or f"call_{len(calls)}", name=c["function"]["name"], arguments=args
            )
        )
    usage = data.get("usage") or {}
    return Completion(
        message=Message(role="assistant", content=msg.get("content") or "", tool_calls=calls),
        usage=Usage(
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
        ),
        finish_reason=choice.get("finish_reason") or "stop",
        model=data.get("model") or model,
    )


@dataclass
class OpenAICompatible:
    """A chat-completions endpoint we serve ourselves (vLLM or llama.cpp)."""

    base_url: str
    model: str
    revision: str = ""
    api_key: str = "none"
    timeout: float = 600.0
    client: httpx.Client | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return f"{self.model}@{self.revision}" if self.revision else self.model

    def body(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": to_openai(messages),
            "temperature": params.temperature,
            **self.extra,
        }
        if tools:
            body["tools"] = [t.openai() for t in tools]
        if params.max_tokens is not None:
            body["max_tokens"] = params.max_tokens
        if params.seed is not None:
            body["seed"] = params.seed
        body["chat_template_kwargs"] = {"enable_thinking": params.thinking}
        if params.grammar is not None:
            body["structured_outputs"] = {"grammar": params.grammar}
        elif params.json_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": params.json_schema},
            }
        return body

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        client = self.client or httpx.Client(timeout=self.timeout)
        try:
            r = client.post(
                self.base_url.rstrip("/") + "/chat/completions",
                json=self.body(messages, tools, params),
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
        finally:
            if self.client is None:
                client.close()
        if r.status_code >= 400:
            raise ModelError(f"HTTP {r.status_code}: {r.text[:300]}")
        return from_openai(r.json(), self.name)


# Inspect AI


@dataclass
class InspectModel:
    """Adapter over an Inspect AI model, e.g. ``InspectModel("vllm/<model>")``.

    Imported lazily: Inspect is a study dependency, not a dependency of the checker.
    """

    spec: str
    model_args: dict[str, Any] = field(default_factory=dict)
    _model: Any = None

    @property
    def name(self) -> str:
        return self.spec

    def _get(self) -> Any:
        if self._model is None:
            from inspect_ai.model import get_model

            self._model = get_model(self.spec, **self.model_args)
        return self._model

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        import asyncio

        return asyncio.run(self.acomplete(messages, tools, params))

    async def acomplete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        from addsup.analyst import inspect_bridge as ib

        out = await self._get().generate(
            input=ib.to_inspect_messages(messages),
            tools=[ib.to_inspect_tool(t) for t in tools],
            config=ib.to_inspect_config(params),
        )
        return ib.from_inspect_output(out, self.name)
