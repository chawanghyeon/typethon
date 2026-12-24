import asyncio
from collections.abc import AsyncIterator, Iterator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()

events: list[str] = []


def note(message: str) -> None:
    global events
    events.append(message)


async def numbers(limit: int) -> AsyncIterator[str]:
    for n in range(limit):
        await asyncio.sleep(0)
        yield f"data: {n}\n\n"


def lines(count: int) -> Iterator[bytes]:
    global events
    for i in range(count):
        events.append(f"line {i}")
        yield f"line {i}\n".encode()


class Feed:
    def __init__(self, prefix: str) -> None:
        self.prefix: str = prefix

    async def items(self, count: int) -> AsyncIterator[str]:
        for i in range(count):
            await asyncio.sleep(0)
            yield f"{self.prefix}{i}\n"


async def get_db() -> AsyncIterator[str]:
    global events
    events.append("open db")
    try:
        yield "db"
    finally:
        events.append("close db")


@app.get("/async/{count}")
async def from_async(count: int) -> StreamingResponse:
    return StreamingResponse(numbers(count), media_type="text/event-stream")


@app.get("/sync/{count}")
def from_sync(count: int) -> StreamingResponse:
    return StreamingResponse(lines(count), media_type="application/octet-stream")


@app.get("/nested/{count}")
async def nested(count: int) -> StreamingResponse:
    async def ticks() -> AsyncIterator[str]:
        for i in range(count):
            await asyncio.sleep(0)
            yield f"tick {i};"

    return StreamingResponse(ticks(), media_type="text/plain")


@app.get("/method/{count}")
async def method(count: int) -> StreamingResponse:
    feed = Feed("item-")
    return StreamingResponse(feed.items(count), media_type="text/plain")


@app.get("/list")
async def listed() -> StreamingResponse:
    return StreamingResponse(["a\n", "b\n", "c\n"], media_type="text/plain")


@app.get("/custom")
async def custom() -> StreamingResponse:
    return StreamingResponse(lines(2), status_code=201, headers={"x-kind": "stream"}, media_type="text/plain")


@app.get("/length")
async def length() -> StreamingResponse:
    return StreamingResponse(lines(2), headers={"content-length": "14"}, media_type="text/plain")


@app.get("/dependency/{count}")
async def with_dependency(count: int, db: Annotated[str, Depends(get_db)]) -> StreamingResponse:
    global events
    events.append("handler")
    return StreamingResponse(lines(count), media_type="text/plain")


@app.get("/background/{count}")
async def with_background(count: int, tasks: BackgroundTasks) -> StreamingResponse:
    tasks.add_task(note, "background")
    return StreamingResponse(lines(count), media_type="text/plain")


@app.get("/guarded/{count}")
async def guarded(count: int) -> StreamingResponse:
    global events
    try:
        return StreamingResponse(lines(count), media_type="text/plain")
    finally:
        events.append("finally")


@app.get("/events")
async def seen() -> list[str]:
    return events


@app.delete("/events")
async def clear() -> dict[str, int]:
    global events
    count = len(events)
    events.clear()
    return {"cleared": count}
