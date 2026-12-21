"""The wrapper in front of the model server (T602).

An OpenAI-compatible proxy for ``/v1/chat/completions`` with:

- a bounded queue: at most ``max_active`` requests at the server and ``max_waiting`` in
  line; anything more gets an immediate plain overload answer (HTTP 503, Retry-After);
- deadlines: a request that is not finished within ``deadline_s`` (waiting included) gets
  HTTP 504, or, once streaming has started, a final error event;
- cancellation that reaches the server: when the client goes away, the upstream request
  is closed, which vLLM and the llama.cpp server take as an abort;
- a supervisor that restarts the server process when its health check fails.

Nothing in a request body is logged (rule 9).

    uvicorn addsup.serving.wrapper:app   # ADDSUP_UPSTREAM=http://127.0.0.1:8000
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

OVERLOAD = "The model server is busy. Try again in a few seconds."
DEADLINE = "The answer took longer than the deadline and was stopped."


@dataclass
class Stats:
    accepted: int = 0
    rejected: int = 0
    deadline: int = 0
    cancelled: int = 0
    completed: int = 0
    active: int = 0
    waiting: int = 0

    def as_dict(self) -> dict[str, int]:
        return dict(self.__dict__)


def create_wrapper(
    upstream: str,
    max_active: int = 8,
    max_waiting: int = 32,
    deadline_s: float = 120.0,
    client: httpx.AsyncClient | None = None,
) -> FastAPI:
    app = FastAPI(title="AddsUp model wrapper", docs_url=None, redoc_url=None)
    stats = Stats()
    slots = asyncio.Semaphore(max_active)
    http = client or httpx.AsyncClient(base_url=upstream, timeout=httpx.Timeout(None))
    app.state.stats = stats

    @app.get("/health")
    async def health() -> Response:
        try:
            r = await http.get("/health", timeout=5.0)
            ok = r.status_code == 200
        except httpx.HTTPError:
            ok = False
        return JSONResponse({"upstream": ok, **stats.as_dict()}, status_code=200 if ok else 503)

    @app.get("/stats")
    async def get_stats() -> dict[str, int]:
        return stats.as_dict()

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Response:
        # Admission and counting happen before the first await, so a burst cannot slip
        # past the bound while earlier requests are still reading their bodies.
        if stats.active + stats.waiting >= max_active + max_waiting:
            stats.rejected += 1
            return JSONResponse(
                {"error": {"message": OVERLOAD, "type": "overloaded"}},
                status_code=503,
                headers={"Retry-After": "5"},
            )
        stats.waiting += 1
        deadline = time.monotonic() + deadline_s
        try:
            body = await request.json()
            await asyncio.wait_for(slots.acquire(), timeout=deadline - time.monotonic())
        except TimeoutError:
            stats.deadline += 1
            return JSONResponse({"error": {"message": DEADLINE, "type": "deadline"}}, 504)
        finally:
            stats.waiting -= 1
        stats.active += 1
        stats.accepted += 1
        released = False

        def release() -> None:
            nonlocal released
            if not released:
                released = True
                stats.active -= 1
                slots.release()

        left = max(0.0, deadline - time.monotonic())
        if not body.get("stream"):
            try:
                r = await asyncio.wait_for(http.post("/v1/chat/completions", json=body), left)
                stats.completed += 1
                return Response(
                    r.content,
                    status_code=r.status_code,
                    media_type=r.headers.get("content-type", "application/json"),
                )
            except TimeoutError:
                stats.deadline += 1
                return JSONResponse({"error": {"message": DEADLINE, "type": "deadline"}}, 504)
            except asyncio.CancelledError:
                stats.cancelled += 1
                raise
            finally:
                release()

        upstream_req = http.build_request("POST", "/v1/chat/completions", json=body)
        try:
            resp = await asyncio.wait_for(http.send(upstream_req, stream=True), left)
        except TimeoutError:
            release()
            stats.deadline += 1
            return JSONResponse({"error": {"message": DEADLINE, "type": "deadline"}}, 504)
        except BaseException:
            release()
            raise

        async def relay() -> AsyncIterator[bytes]:
            finished = False
            try:
                it = resp.aiter_raw().__aiter__()
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    try:
                        chunk = await asyncio.wait_for(it.__anext__(), remaining)
                    except StopAsyncIteration:
                        break
                    yield chunk
                finished = True
                stats.completed += 1
            except TimeoutError:
                stats.deadline += 1
                err = {"error": {"message": DEADLINE, "type": "deadline"}}
                yield f"data: {json.dumps(err)}\n\n".encode()
                finished = True
            finally:
                if not finished:
                    stats.cancelled += 1
                await resp.aclose()  # closes the upstream connection: the server aborts
                release()

        return StreamingResponse(
            relay(),
            status_code=resp.status_code,
            media_type=resp.headers.get("content-type", "text/event-stream"),
        )

    return app


@dataclass
class Supervisor:
    """Keeps the model server running: ``check()`` restarts it after ``failures`` failed
    health checks in a row, or when the process has exited."""

    cmd: Sequence[str]
    health: Callable[[], bool]
    failures: int = 3
    start: Callable[[Sequence[str]], Any] = field(default=lambda cmd: subprocess.Popen(list(cmd)))
    process: Any = None
    restarts: int = 0
    _bad: int = 0

    def ensure(self) -> None:
        if self.process is None:
            self.process = self.start(self.cmd)

    def check(self) -> bool:
        self.ensure()
        exited = self.process.poll() is not None
        healthy = not exited and self.health()
        self._bad = 0 if healthy else self._bad + 1
        if exited or self._bad >= self.failures:
            self.restart()
            return False
        return healthy

    def restart(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.process = self.start(self.cmd)
        self.restarts += 1
        self._bad = 0


def _from_env() -> FastAPI:
    return create_wrapper(
        os.environ.get("ADDSUP_UPSTREAM", "http://127.0.0.1:8000"),
        max_active=int(os.environ.get("ADDSUP_MAX_ACTIVE", "8")),
        max_waiting=int(os.environ.get("ADDSUP_MAX_WAITING", "32")),
        deadline_s=float(os.environ.get("ADDSUP_DEADLINE_S", "120")),
    )


def __getattr__(name: str) -> Any:
    if name == "app":
        return _from_env()
    raise AttributeError(name)
