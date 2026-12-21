"""A fake OpenAI-compatible server for the serving tests: streams words slowly and
records whether each stream finished or was aborted by the client."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse


def fake_app(words: int = 10, delay: float = 0.02, answer: str | None = None) -> FastAPI:
    app = FastAPI()
    app.state.log = {"started": 0, "finished": 0, "aborted": 0, "bodies": 0}
    log = app.state.log

    @app.get("/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Response:
        body = await request.json()
        log["bodies"] += 1
        log["started"] += 1
        text = answer or " ".join(f"w{i}" for i in range(words))
        if not body.get("stream"):
            await asyncio.sleep(delay * words)
            log["finished"] += 1
            return JSONResponse(
                {
                    "choices": [
                        {"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": words},
                }
            )

        async def gen() -> AsyncIterator[bytes]:
            try:
                for piece in text.split(" "):
                    await asyncio.sleep(delay)
                    chunk = {"choices": [{"delta": {"content": piece + " "}, "index": 0}]}
                    yield f"data: {json.dumps(chunk)}\n\n".encode()
                usage = {
                    "choices": [],
                    "usage": {"prompt_tokens": 10, "completion_tokens": len(text.split())},
                }
                yield f"data: {json.dumps(usage)}\n\n".encode()
                yield b"data: [DONE]\n\n"
                log["finished"] += 1
            except (asyncio.CancelledError, GeneratorExit):
                log["aborted"] += 1
                raise

        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextmanager
def serve(app: Any) -> Iterator[str]:
    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False)
    )
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        t.join(timeout=5)
