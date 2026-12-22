import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()


async def numbers(limit: int) -> AsyncIterator[str]:
    for n in range(limit):
        await asyncio.sleep(0)
        yield f"data: {n}\n\n"


@asynccontextmanager
async def traced(name: str) -> AsyncGenerator[str, None]:
    await asyncio.sleep(0)
    try:
        yield name.upper()
    finally:
        await asyncio.sleep(0)


@app.get("/events")
async def events(limit: int = 3) -> StreamingResponse:
    return StreamingResponse(numbers(limit), media_type="text/event-stream")


@app.get("/sum")
async def total(limit: int = 4) -> dict[str, int]:
    found = 0
    async for line in numbers(limit):
        found += len(line)
    return {"length": found}


@app.get("/traced/{name}")
async def show(name: str) -> dict[str, str]:
    async with traced(name) as shown:
        return {"name": shown}
