import asyncio
from collections.abc import AsyncIterable

import fastapi.routing
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel

fastapi.routing._PING_INTERVAL = 0.3

app = FastAPI()

events: list[str] = []


class Tick(BaseModel):
    n: int


@app.get("/lines/{limit}")
async def lines(limit: int) -> AsyncIterable[Tick]:
    global events
    try:
        for i in range(limit):
            events.append(f"line {i}")
            yield Tick(n=i)
            await asyncio.sleep(0.2)
    finally:
        events.append("closed lines")


@app.get("/events/{limit}", response_class=EventSourceResponse)
async def tick_events(limit: int) -> AsyncIterable[Tick]:
    for i in range(limit):
        yield Tick(n=i)
        await asyncio.sleep(0.05)


@app.get("/idle", response_class=EventSourceResponse)
async def idle() -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data="first", id="1")
    await asyncio.sleep(0.8)
    yield ServerSentEvent(data="last", id="2")


@app.get("/chunks/{limit}", response_class=StreamingResponse)
async def chunks(limit: int) -> AsyncIterable[str]:
    for i in range(limit):
        yield f"chunk {i}\n"
        await asyncio.sleep(0.05)


@app.get("/broken", response_class=StreamingResponse)
async def broken() -> AsyncIterable[str]:
    yield "first\n"
    await asyncio.sleep(0.05)
    raise ValueError("boom")


@app.get("/log")
async def seen() -> list[str]:
    return events
