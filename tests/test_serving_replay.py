"""T601: the replay set is recorded from the analyst and replayed in three shapes."""

from __future__ import annotations

from pathlib import Path

import pytest

from addsup.analyst.fake import FakeModel
from addsup.analyst.question import demo_questions
from addsup.service import Service
from addsup.serving.replay import SHAPES, Request, length_bucket, read, record, shape, write


@pytest.fixture(scope="module")
def svc() -> Service:
    return Service.load("demo")


@pytest.fixture(scope="module")
def recorded(svc: Service) -> list[Request]:
    qs = [q for q in demo_questions() if q.id in {"demo-exmp-two", "demo-smpl-bal"}]
    return record(FakeModel(error_rate=0.0), svc, qs, arms=("V1",))


def test_record_captures_every_request(recorded: list[Request]) -> None:
    assert recorded, "the analyst asked the model at least once"
    assert {r.company for r in recorded} == {"EXMP", "SMPL"}
    ids = [r.id for r in recorded]
    assert len(ids) == len(set(ids))
    for r in recorded:
        assert r.messages and r.messages[0]["role"] == "system"
        assert r.prompt_chars > 0
        assert r.arm == "V1"


def test_study_companies_are_refused(svc: Service) -> None:
    q = next(q for q in demo_questions() if q.id == "demo-exmp-two")
    with pytest.raises(ValueError, match="development companies only"):
        record(FakeModel(error_rate=0.0), svc, [q], arms=("V1",), study_ciks=[1001])


def test_shapes(recorded: list[Request]) -> None:
    rep = shape(recorded, "repeated", rate=2.0)
    assert len({r.company for r in rep}) == 1
    assert [r.arrival for r in rep] == [i / 2.0 for i in range(len(rep))]

    mixed = shape(recorded, "mixed", rate=2.0)
    assert sorted(r.id for r in mixed) == sorted(r.id for r in recorded)
    assert mixed[0].company != mixed[1].company, "round robin over companies"

    burst = shape(recorded, "burst")
    assert [r.id for r in burst] == [r.id for r in mixed]
    assert all(r.arrival == 0.0 for r in burst)

    assert all(r.arrival == 0.0 for r in recorded), "shaping copies, never mutates"
    with pytest.raises(ValueError):
        shape(recorded, "sideways")
    assert set(SHAPES) == {"repeated", "mixed", "burst"}


def test_openai_body_and_roundtrip(tmp_path: Path, recorded: list[Request]) -> None:
    r = recorded[0]
    body = r.openai_body("served-model")
    assert body["model"] == "served-model"
    assert body["stream"] is True
    assert body["stream_options"] == {"include_usage": True}
    assert body["messages"] == r.messages
    plain = r.openai_body("m", stream=False)
    assert "stream_options" not in plain

    path = tmp_path / "replay.jsonl"
    assert write(recorded, path) == len(recorded)
    assert read(path) == recorded


def test_length_buckets(recorded: list[Request]) -> None:
    r = recorded[0]
    assert length_bucket(r, edges=(r.prompt_chars + 1, r.prompt_chars + 2)) == "short"
    assert length_bucket(r, edges=(r.prompt_chars, r.prompt_chars + 1)) == "medium"
    assert length_bucket(r, edges=(1, 2)) == "long"
