"""The fake model as an Inspect model provider, ``--model addsup/fake``, so that the study
tasks run offline. Real models use Inspect's own ``vllm`` or ``openai-api`` providers.
Registered through the ``inspect_ai`` entry point in ``pyproject.toml``."""

from __future__ import annotations

from typing import Any

from inspect_ai.model import ChatMessage, GenerateConfig, ModelAPI, ModelOutput, modelapi
from inspect_ai.tool import ToolChoice, ToolInfo

from addsup.analyst.fake import FakeModel
from addsup.analyst.gateway import Model
from addsup.analyst.inspect_bridge import (
    from_inspect_config,
    from_inspect_messages,
    from_inspect_tool,
    to_inspect_output,
)


class AddsupModelAPI(ModelAPI):
    def __init__(
        self,
        model_name: str,
        base_url: str | None = None,
        api_key: str | None = None,
        config: GenerateConfig = GenerateConfig(),  # noqa: B008
        **model_args: Any,
    ) -> None:
        super().__init__(model_name, base_url, api_key, [], config)
        if model_name != "fake":
            raise ValueError(f"unknown addsup model {model_name!r}; only 'fake'")
        self.inner: Model = FakeModel(
            error_rate=float(model_args.get("error_rate", 0.15)),
            seed=int(model_args.get("seed", 0)),
        )

    async def generate(
        self,
        input: list[ChatMessage],
        tools: list[ToolInfo],
        tool_choice: ToolChoice,
        config: GenerateConfig,
    ) -> ModelOutput:
        out = self.inner.complete(
            from_inspect_messages(input),
            [from_inspect_tool(t) for t in tools],
            from_inspect_config(config),
        )
        return to_inspect_output(out)


@modelapi(name="addsup")
def addsup() -> type[ModelAPI]:
    return AddsupModelAPI
