"""T602: the wrapper's bounded queue, deadlines, cancellation and restarts."""

from __future__ import annotations

import concurrent.futures as cf
import time
from collections.abc import MutableMapping
from typing import Any

import httpx

from addsup.serving.wrapper import OVERLOAD, Supervisor, create_wrapper
from tests.fake_llm_server import fake_app, serve

BODY: dict[str, Any] = {
    "model": "m",
    "messages": [{"role": "user", "content": "hi"}],
    "stream": True,
}


def test_streams_through_and_counts() -> None:
    up = fake_app(words=5, delay=0.01)
    with serve(up) as upstream, serve(create_wrapper(upstream)) as url:
        r = httpx.post(f"{url}/v1/chat/completions", json=BODY, timeout=10)
        assert r.status_code == 200 and "w4" in r.text and "[DONE]" in r.text
        plain = httpx.post(f"{url}/v1/chat/completions", json={**BODY, "stream": False}, timeout=10)
        assert plain.json()["choices"][0]["message"]["content"].startswith("w0")
        stats = httpx.get(f"{url}/stats").json()
        assert stats["completed"] == 2 and stats["active"] == 0
        assert httpx.get(f"{url}/health").json()["upstream"] is True


def test_overload_gets_a_plain_answer() -> None:
    up = fake_app(words=20, delay=0.05)
    with serve(up) as upstream, serve(create_wrapper(upstream, max_active=1, max_waiting=1)) as url:
        with cf.ThreadPoolExecutor(6) as pool:
            futs = [
                pool.submit(httpx.post, f"{url}/v1/chat/completions", json=BODY, timeout=30)
                for _ in range(6)
            ]
            codes = sorted(f.result().status_code for f in futs)
        assert codes.count(200) >= 2 and 503 in codes
        rejected = next(f.result() for f in futs if f.result().status_code == 503)
        assert rejected.json()["error"]["message"] == OVERLOAD
        assert rejected.headers["retry-after"] == "5"


def test_deadline() -> None:
    up = fake_app(words=50, delay=0.05)
    with serve(up) as upstream, serve(create_wrapper(upstream, deadline_s=0.3)) as url:
        r = httpx.post(f"{url}/v1/chat/completions", json=BODY, timeout=10)
        assert r.status_code == 200 and '"type": "deadline"' in r.text and "[DONE]" not in r.text
        plain = httpx.post(f"{url}/v1/chat/completions", json={**BODY, "stream": False}, timeout=10)
        assert plain.status_code == 504
        time.sleep(0.3)
        assert up.state.log["aborted"] >= 1


def test_cancellation_reaches_the_server() -> None:
    up = fake_app(words=100, delay=0.05)
    with serve(up) as upstream, serve(create_wrapper(upstream)) as url:
        with (
            httpx.Client(timeout=10) as client,
            client.stream("POST", f"{url}/v1/chat/completions", json=BODY) as r,
        ):
            for _ in r.iter_bytes():
                break  # the client goes away after the first chunk
        for _ in range(100):
            if up.state.log["aborted"]:
                break
            time.sleep(0.05)
        assert up.state.log["aborted"] == 1 and up.state.log["finished"] == 0
        assert httpx.get(f"{url}/stats").json()["active"] == 0


class _Proc:
    def __init__(self, alive: bool = True) -> None:
        self.alive, self.terminated = alive, False

    def poll(self) -> int | None:
        return None if self.alive else 1

    def terminate(self) -> None:
        self.terminated, self.alive = True, False

    def wait(self, timeout: float) -> int:
        return 0

    def kill(self) -> None:
        self.alive = False


def test_supervisor_restarts() -> None:
    started: list[_Proc] = []
    healthy = {"ok": True}

    def start(cmd: Any) -> _Proc:
        started.append(_Proc())
        return started[-1]

    sup = Supervisor(["server"], health=lambda: healthy["ok"], failures=2, start=start)
    assert sup.check() is True and sup.restarts == 0
    healthy["ok"] = False
    assert sup.check() is False and sup.restarts == 0
    assert sup.check() is False and sup.restarts == 1 and started[0].terminated
    healthy["ok"] = True
    started[-1].alive = False  # the process died
    sup.check()
    assert sup.restarts == 2 and len(started) == 3


def test_a_burst_cannot_slip_past_the_bound() -> None:
    """All requests arrive before any body has: exactly max_active + max_waiting get in,
    the rest get the overload answer at once. The body arrives late, as over a socket."""
    import asyncio
    import json as _json

    up = fake_app(words=10, delay=0.02)
    with serve(up) as upstream:
        app = create_wrapper(upstream, max_active=1, max_waiting=1)
        payload = _json.dumps({**BODY, "stream": False}).encode()

        async def call() -> int:
            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": "/v1/chat/completions",
                "raw_path": b"/v1/chat/completions",
                "query_string": b"",
                "root_path": "",
                "headers": [(b"content-type", b"application/json")],
                "client": ("127.0.0.1", 1),
                "server": ("w", 80),
            }
            sent = False
            status = 0

            async def receive() -> dict[str, Any]:
                nonlocal sent
                if sent:
                    await asyncio.sleep(3600)  # the client stays connected
                sent = True
                await asyncio.sleep(0.05)  # the body arrives after every request has
                return {"type": "http.request", "body": payload, "more_body": False}

            async def send(message: MutableMapping[str, Any]) -> None:
                nonlocal status
                if message["type"] == "http.response.start":
                    status = int(message["status"])

            await app(scope, receive, send)
            return status

        async def burst() -> list[int]:
            return list(await asyncio.gather(*(call() for _ in range(10))))

        codes = asyncio.run(burst())
    assert codes.count(503) == 8 and codes.count(200) == 2, codes
