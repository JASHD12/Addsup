"""T413: the checker environment (TRL environment_factory contract and OpenEnv adapter)."""

from __future__ import annotations

import importlib
import inspect
import json
import sys
import types
from collections.abc import Iterator
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict, Field

from addsup.analyst.score import Score
from addsup.env import CheckerEnv, StudyCompanyError, make_factory, reward
from addsup.env.checker_env import TOOL_NAMES

ROW: dict[str, Any] = {
    "id": "q1",
    "company": "EXMP",
    "period": "FY2024",
    "as_of": "2025-06-30",
    "required": [{"metric": "revenue", "period": "FY2024"}],
    "prompt": [{"role": "user", "content": "Summarise EXMP's revenue for FY2024."}],
}


def _answer(value: str, scale: str = "billion") -> str:
    return json.dumps(
        {
            "prose": f"EXMP's revenue for fiscal 2024 was ${value} {scale}.",
            "figures": [
                {
                    "metric": "revenue",
                    "period": "FY2024",
                    "value": value,
                    "unit": "USD",
                    "scale": scale,
                }
            ],
        }
    )


@pytest.fixture
def env() -> CheckerEnv:
    e = make_factory("demo")()
    e.reset(**ROW)
    return e


def test_trl_sees_exactly_the_tools() -> None:
    # TRL 1.20 offers every public function of the class except reset and get_reward.
    public = [
        n
        for n, _ in inspect.getmembers(CheckerEnv, predicate=inspect.isfunction)
        if n not in ("reset", "get_reward") and not n.startswith("_")
    ]
    assert sorted(public) == sorted(TOOL_NAMES)
    for n in public:
        fn = getattr(CheckerEnv, n)
        doc = inspect.getdoc(fn) or ""
        assert "Args:" in doc and "Returns:" in doc, n
        hints = inspect.get_annotations(fn, eval_str=True)
        assert hints.pop("return") is str and all(h is str for h in hints.values()), n


def test_reset_returns_the_task(env: CheckerEnv) -> None:
    text = env.reset(**ROW)
    assert "EXMP" in text and "submit_answer" in text


def test_verified_answer_earns_one(env: CheckerEnv) -> None:
    facts = json.loads(env.get_facts("EXMP", "revenue", "FY2024"))
    assert facts["rows"]
    assert json.loads(env.submit_answer(_answer("27.2")))["accepted"] is True
    assert env.get_reward() == pytest.approx(1.0)


def test_contradicted_answer_earns_minus_one(env: CheckerEnv) -> None:
    env.submit_answer(_answer("29.9"))
    assert env.get_reward() == pytest.approx(-1.0)


def test_no_answer_or_missing_required_earns_zero(env: CheckerEnv) -> None:
    assert env.get_reward() == 0.0
    env.reset(**ROW)
    other = json.dumps(
        {
            "prose": "Net income was $1 billion.",
            "figures": [
                {"metric": "net_income", "period": "FY2024", "value": "1", "scale": "billion"}
            ],
        }
    )
    env.submit_answer(other)
    assert env.get_reward() == 0.0


def test_unreadable_answer_is_refused(env: CheckerEnv) -> None:
    assert json.loads(env.submit_answer("no json here"))["accepted"] is False
    assert env.get_reward() == 0.0


def test_reward_formula() -> None:
    s = Score(
        question_id="q",
        arm="env",
        status="ok",
        stated=4,
        verified=3,
        contradicted=1,
        required=2,
        required_stated=2,
    )
    assert reward(s) == pytest.approx(0.5)
    assert reward(s.model_copy(update={"required_stated": 1})) == 0.0
    assert reward(s.model_copy(update={"stated": 1, "verified": 1, "contradicted": 0})) == 0.5


def test_as_of_hides_later_filings() -> None:
    e = make_factory("demo")()
    e.reset(**{**ROW, "as_of": "2024-06-30"})
    rows = json.loads(e.get_facts("EXMP", "eps_diluted", "FY2024"))["rows"]
    assert rows and all(r["filed"] <= "2024-06-30" for r in rows)


def test_study_companies_are_refused() -> None:
    e = make_factory("demo", forbidden_ciks=[1001])()
    with pytest.raises(StudyCompanyError):
        e.reset(**ROW)


def test_tool_call_limit() -> None:
    e = make_factory("demo")()
    e.reset(**ROW)
    for _ in range(30):
        e.calc("1+1")
    assert "limit" in json.loads(e.calc("1+1"))["error"]


def test_rollouts_are_isolated() -> None:
    factory = make_factory("demo")
    a, b = factory(), factory()
    a.reset(**ROW)
    b.reset(**ROW)
    a.submit_answer(_answer("27.2"))
    assert a.get_reward() == pytest.approx(1.0) and b.get_reward() == 0.0


# -- OpenEnv adapter, with minimal stand-ins for the openenv package --------------------


@pytest.fixture
def openenv_stub(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    seen: dict[str, Any] = {}

    class Action(BaseModel):
        model_config = ConfigDict(extra="forbid")
        metadata: dict[str, Any] = Field(default_factory=dict)

    class Observation(BaseModel):
        model_config = ConfigDict(extra="forbid")
        done: bool = False
        reward: float | None = None
        metadata: dict[str, Any] = Field(default_factory=dict)

    class State(BaseModel):
        model_config = ConfigDict(extra="allow", validate_assignment=True)
        episode_id: str | None = None
        step_count: int = 0

    class Environment:
        def __init__(self, transform: Any = None, rubric: Any = None) -> None:
            self.transform, self.rubric = transform, rubric

    def create_app(env: Any, action_cls: Any, observation_cls: Any, **kw: Any) -> str:
        seen.update(env=env, action=action_cls, observation=observation_cls, **kw)
        return "app"

    mods = {
        "openenv": types.ModuleType("openenv"),
        "openenv.core": types.ModuleType("openenv.core"),
        "openenv.core.env_server": types.ModuleType("openenv.core.env_server"),
        "openenv.core.env_server.interfaces": types.ModuleType("i"),
        "openenv.core.env_server.types": types.ModuleType("t"),
    }
    mods["openenv.core.env_server"].create_app = create_app  # type: ignore[attr-defined]
    mods["openenv.core.env_server.interfaces"].Environment = Environment  # type: ignore[attr-defined]
    for name, cls in (("Action", Action), ("Observation", Observation), ("State", State)):
        setattr(mods["openenv.core.env_server.types"], name, cls)
    for k, v in mods.items():
        monkeypatch.setitem(sys.modules, k, v)
    monkeypatch.delitem(sys.modules, "addsup.env.openenv_app", raising=False)
    yield seen
    sys.modules.pop("addsup.env.openenv_app", None)


def test_openenv_episode(openenv_stub: dict[str, Any]) -> None:
    mod = importlib.import_module("addsup.env.openenv_app")
    assert mod.app == "app" and openenv_stub["env_name"] == "addsup"
    env = openenv_stub["env"]()
    obs = env.reset(**ROW)
    assert "EXMP" in obs.text and not obs.done
    obs = env.step(
        mod.ToolAction(tool="get_facts", arguments={"company": "EXMP", "metric": "revenue"})
    )
    assert json.loads(obs.text)["rows"] and not obs.done
    obs = env.step(mod.ToolAction(tool="reset"))
    assert "error" in obs.text
    obs = env.step(mod.ToolAction(tool="submit_answer", arguments={"answer": _answer("27.2")}))
    assert obs.done and obs.reward == pytest.approx(1.0) and obs.score["verified"] == 1
    assert env.state.step_count == 3
