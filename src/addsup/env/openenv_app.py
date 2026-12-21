"""The checker environment as an OpenEnv server (T413), for a Docker Space.

    pip install "addsup[env]"   # openenv 1.1.0
    uvicorn addsup.env.openenv_app:app --port 8000

One action calls one tool: ``{"tool": "get_facts", "arguments": {...}}``. The episode ends
when ``submit_answer`` is called or the step limit is reached; the final observation
carries the checker's reward and its counts.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

from openenv.core.env_server import create_app
from openenv.core.env_server.interfaces import Environment
from openenv.core.env_server.types import Action, Observation, State
from pydantic import Field

from addsup.env.checker_env import TOOL_NAMES, CheckerEnv
from addsup.service import Service


class ToolAction(Action):  # type: ignore[misc]
    tool: str = Field(description="One of " + ", ".join(TOOL_NAMES))
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolObservation(Observation):  # type: ignore[misc]
    text: str = Field(default="", description="The tool's JSON result, or the task")
    score: dict[str, Any] | None = Field(default=None, description="The checker's counts")


class AddsupEnvironment(Environment):  # type: ignore[misc]
    SUPPORTS_CONCURRENT_SESSIONS = True
    MAX_STEPS = 32

    _service: Service | None = None

    def __init__(self) -> None:
        super().__init__()
        if AddsupEnvironment._service is None:
            AddsupEnvironment._service = Service.load(os.environ.get("ADDSUP_SNAPSHOT", "demo"))
        forbidden = os.environ.get("ADDSUP_FORBIDDEN_CIKS", "")
        self._env = CheckerEnv(
            service=AddsupEnvironment._service,
            forbidden_ciks=[int(c) for c in forbidden.split(",") if c.strip()],
        )
        self._state = State(episode_id=None, step_count=0)

    def reset(
        self, seed: int | None = None, episode_id: str | None = None, **kwargs: Any
    ) -> ToolObservation:
        text = self._env.reset(**kwargs)
        self._state = State(episode_id=episode_id or uuid.uuid4().hex, step_count=0)
        return ToolObservation(text=text)

    def step(
        self, action: ToolAction, timeout_s: float | None = None, **kwargs: Any
    ) -> ToolObservation:
        self._state.step_count += 1
        if action.tool not in TOOL_NAMES:
            text = f'{{"error": "no tool {action.tool}"}}'
        else:
            try:
                text = getattr(self._env, action.tool)(**action.arguments)
            except TypeError as e:
                text = f'{{"error": "{e}"}}'
        done = action.tool == "submit_answer" or self._state.step_count >= self.MAX_STEPS
        if not done:
            return ToolObservation(text=text)
        result = self._env.result
        return ToolObservation(
            text=text, done=True, reward=self._env.get_reward(), score=result.model_dump()
        )

    @property
    def state(self) -> State:
        return self._state


app = create_app(AddsupEnvironment, ToolAction, ToolObservation, env_name="addsup")
