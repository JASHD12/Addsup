"""The tool-calling loop shared by every agent of every arm. No agent framework."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from addsup.analyst.gateway import Message, Model, Params, ToolSpec
from addsup.analyst.tools import Tools
from addsup.analyst.trace import Tracer

MAX_STEPS = 12


@dataclass
class AgentRun:
    messages: list[Message]
    final: str
    steps: int
    tool_calls: int
    finished: bool = True
    calls: list[str] = field(default_factory=list)


def run_agent(
    model: Model,
    messages: Sequence[Message],
    tools: Tools | None,
    params: Params,
    tracer: Tracer,
    agent: str,
    max_steps: int = MAX_STEPS,
) -> AgentRun:
    """Call the model until it answers without a tool call, or ``max_steps`` is reached.

    :class:`addsup.analyst.budget.BudgetExceeded` passes through: the arm decides.
    """
    history = list(messages)
    specs: Sequence[ToolSpec] = tools.specs if tools is not None else ()
    n_calls = 0
    names: list[str] = []
    with tracer.span(
        f"invoke_agent {agent}", gen_ai__operation__name="invoke_agent", gen_ai__agent__name=agent
    ) as agent_span:
        for step in range(1, max_steps + 1):
            with tracer.span(
                f"chat {model.name}",
                gen_ai__operation__name="chat",
                gen_ai__request__model=model.name,
                gen_ai__request__temperature=params.temperature,
                addsup__thinking=params.thinking,
                addsup__step=step,
            ) as span:
                if tracer.record_content:
                    span.event("gen_ai.input", last=history[-1].model_dump(mode="json"))
                out = model.complete(history, specs, params)
                span.set(
                    gen_ai__usage__input_tokens=out.usage.input_tokens,
                    gen_ai__usage__output_tokens=out.usage.output_tokens,
                    gen_ai__response__finish_reasons=[out.finish_reason],
                    gen_ai__response__model=out.model,
                    addsup__cached=out.cached,
                )
                if tracer.record_content:
                    span.event("gen_ai.output", message=out.message.model_dump(mode="json"))
            history.append(out.message)
            if not out.message.tool_calls or tools is None:
                agent_span.set(addsup__steps=step, addsup__tool_calls=n_calls)
                return AgentRun(history, out.message.content, step, n_calls, True, names)
            for call in out.message.tool_calls:
                with tracer.span(
                    f"execute_tool {call.name}",
                    gen_ai__operation__name="execute_tool",
                    gen_ai__tool__name=call.name,
                    gen_ai__tool__call__id=call.id,
                ) as tspan:
                    result = tools.call(call)
                    if tracer.record_content:
                        tspan.event("gen_ai.tool.io", arguments=call.arguments, result=result)
                n_calls += 1
                names.append(call.name)
                history.append(
                    Message(role="tool", content=result, tool_call_id=call.id, name=call.name)
                )
        agent_span.set(addsup__steps=max_steps, addsup__tool_calls=n_calls)
        agent_span.status = "ERROR: step limit"
    return AgentRun(history, history[-1].content, max_steps, n_calls, False, names)
