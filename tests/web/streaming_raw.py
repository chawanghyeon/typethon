import asyncio
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()

events: list[str] = []
flow: list[str] = []


async def ticks(limit: int) -> AsyncIterator[str]:
    global events
    try:
        for i in range(limit):
            events.append(f"tick {i}")
            yield f"tick {i}\n"
            await asyncio.sleep(0.2)
    finally:
        events.append("closed")


async def broken() -> AsyncIterator[str]:
    yield "first\n"
    await asyncio.sleep(0.05)
    raise ValueError("boom")


async def endless() -> AsyncIterator[str]:
    global flow
    try:
        while True:
            flow.append("x")
            yield "x" * 4096
    finally:
        flow.append("closed")


@app.get("/ticks/{limit}")
async def ticks_route(limit: int) -> StreamingResponse:
    return StreamingResponse(ticks(limit), media_type="text/plain")


@app.get("/broken")
async def broken_route() -> StreamingResponse:
    return StreamingResponse(broken(), media_type="text/plain")


@app.get("/endless")
async def endless_route() -> StreamingResponse:
    return StreamingResponse(endless(), media_type="text/plain")


@app.get("/events")
async def seen() -> list[str]:
    return events


@app.get("/flow")
async def flowed() -> dict[str, int]:
    return {"length": len(flow), "closed": len([item for item in flow if item == "closed"])}
