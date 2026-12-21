"""Conversion between our gateway types and Inspect AI's, both ways.

Used by :class:`addsup.analyst.gateway.InspectModel` (our arms on an Inspect model) and by
the ``addsup`` Inspect model provider (an Inspect task on one of our models, e.g. the fake).
Inspect is imported here only; the checker never needs it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from inspect_ai.model import (
    ChatMessage,
    ChatMessageAssistant,
    ChatMessageSystem,
    ChatMessageTool,
    ChatMessageUser,
    GenerateConfig,
    ModelOutput,
    ModelUsage,
)
from inspect_ai.tool import ToolCall as InspectToolCall
from inspect_ai.tool import ToolInfo, ToolParams

from addsup.analyst.gateway import Completion, Message, Params, ToolCall, ToolSpec, Usage


def to_inspect_messages(messages: Sequence[Message]) -> list[ChatMessage]:
    out: list[ChatMessage] = []
    for m in messages:
        if m.role == "system":
            out.append(ChatMessageSystem(content=m.content))
        elif m.role == "user":
            out.append(ChatMessageUser(content=m.content))
        elif m.role == "assistant":
            out.append(
                ChatMessageAssistant(
                    content=m.content,
                    tool_calls=[
                        InspectToolCall(id=c.id, function=c.name, arguments=dict(c.arguments))
                        for c in m.tool_calls
                    ]
                    or None,
                )
            )
        else:
            out.append(
                ChatMessageTool(content=m.content, tool_call_id=m.tool_call_id, function=m.name)
            )
    return out


def from_inspect_messages(messages: Sequence[ChatMessage]) -> list[Message]:
    out: list[Message] = []
    for m in messages:
        text = m.text
        if isinstance(m, ChatMessageAssistant):
            calls = [
                ToolCall(id=c.id, name=c.function, arguments=dict(c.arguments))
                for c in m.tool_calls or []
            ]
            out.append(Message(role="assistant", content=text, tool_calls=calls))
        elif isinstance(m, ChatMessageTool):
            out.append(
                Message(role="tool", content=text, tool_call_id=m.tool_call_id, name=m.function)
            )
        elif isinstance(m, ChatMessageSystem):
            out.append(Message(role="system", content=text))
        else:
            out.append(Message(role="user", content=text))
    return out


def to_inspect_tool(t: ToolSpec) -> ToolInfo:
    params = dict(t.parameters)
    return ToolInfo(
        name=t.name,
        description=t.description,
        parameters=ToolParams(
            properties=params.get("properties", {}), required=params.get("required", [])
        ),
    )


def from_inspect_tool(t: ToolInfo) -> ToolSpec:
    return ToolSpec(
        name=t.name,
        description=t.description,
        parameters=t.parameters.model_dump(exclude_none=True),
    )


def to_inspect_config(params: Params) -> GenerateConfig:
    extra: dict[str, Any] = {"chat_template_kwargs": {"enable_thinking": params.thinking}}
    if params.grammar is not None:
        extra["structured_outputs"] = {"grammar": params.grammar}
    elif params.json_schema is not None:
        extra["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": params.json_schema},
        }
    return GenerateConfig(
        temperature=params.temperature,
        max_tokens=params.max_tokens,
        seed=params.seed,
        extra_body=extra,
    )


def from_inspect_config(config: GenerateConfig) -> Params:
    extra = config.extra_body or {}
    grammar = (extra.get("structured_outputs") or {}).get("grammar")
    schema = ((extra.get("response_format") or {}).get("json_schema") or {}).get("schema")
    thinking = bool((extra.get("chat_template_kwargs") or {}).get("enable_thinking", False))
    return Params(
        temperature=config.temperature or 0.0,
        max_tokens=config.max_tokens,
        seed=config.seed,
        thinking=thinking,
        grammar=grammar,
        json_schema=schema,
    )


def from_inspect_output(out: ModelOutput, model: str) -> Completion:
    msg = out.message
    calls = [
        ToolCall(id=c.id, name=c.function, arguments=dict(c.arguments))
        for c in msg.tool_calls or []
    ]
    usage = out.usage or ModelUsage()
    return Completion(
        message=Message(role="assistant", content=msg.text, tool_calls=calls),
        usage=Usage(input_tokens=usage.input_tokens, output_tokens=usage.output_tokens),
        finish_reason=str(out.stop_reason),
        model=out.model or model,
    )


def to_inspect_output(c: Completion) -> ModelOutput:
    calls = [
        InspectToolCall(id=t.id, function=t.name, arguments=dict(t.arguments))
        for t in c.message.tool_calls
    ]
    stop = "tool_calls" if calls else ("max_tokens" if c.finish_reason == "length" else "stop")
    out = ModelOutput.from_message(
        ChatMessageAssistant(content=c.message.content, tool_calls=calls or None, model=c.model),
        stop_reason=stop,  # type: ignore[arg-type]
    )
    out.model = c.model
    out.usage = ModelUsage(
        input_tokens=c.usage.input_tokens,
        output_tokens=c.usage.output_tokens,
        total_tokens=c.usage.total,
    )
    return out


class ActiveInspectModel:
    """Our sync :class:`Model` over an Inspect model, for arms run in a worker thread
    from inside an Inspect solver (``anyio.to_thread.run_sync``)."""

    def __init__(self, model: Any):
        self._model = model

    @property
    def name(self) -> str:
        return str(self._model)

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec], params: Params
    ) -> Completion:
        import anyio.from_thread

        async def call() -> Completion:
            out = await self._model.generate(
                input=to_inspect_messages(messages),
                tools=[to_inspect_tool(t) for t in tools],
                config=to_inspect_config(params),
            )
            return from_inspect_output(out, self.name)

        return anyio.from_thread.run(call)
