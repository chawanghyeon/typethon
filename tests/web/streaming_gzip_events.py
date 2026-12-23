import asyncio
from collections.abc import AsyncIterable

import fastapi.routing
from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.sse import EventSourceResponse, ServerSentEvent

fastapi.routing._PING_INTERVAL = 0.3

app = FastAPI()
app.add_middleware(GZipMiddleware, minimum_size=10, exclude_content_types=("text/csv",))


@app.get("/idle", response_class=EventSourceResponse)
async def idle() -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data="first", id="1")
    await asyncio.sleep(0.8)
    yield ServerSentEvent(data="last", id="2")
