import asyncio
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import StreamingResponse

app = FastAPI()
app.add_middleware(GZipMiddleware, minimum_size=500)


async def rows(count: int, width: int) -> AsyncIterator[str]:
    for i in range(count):
        await asyncio.sleep(0)
        yield f"row {i}: " + "ab" * width + "\n"


async def blanks(count: int) -> AsyncIterator[str]:
    for _ in range(count):
        await asyncio.sleep(0)
        yield ""


@app.get("/rows/{count}")
async def table(count: int) -> StreamingResponse:
    return StreamingResponse(rows(count, 40), media_type="text/plain")


@app.get("/events/{count}")
async def events(count: int) -> StreamingResponse:
    return StreamingResponse(rows(count, 40), media_type="text/event-stream")


@app.get("/none")
async def none() -> StreamingResponse:
    return StreamingResponse(rows(0, 1), media_type="text/plain")


@app.get("/blank/{count}")
async def blank(count: int) -> StreamingResponse:
    return StreamingResponse(blanks(count), media_type="text/plain")


@app.get("/varied")
async def varied() -> StreamingResponse:
    return StreamingResponse(rows(3, 5), media_type="text/plain", headers={"vary": "Origin"})


@app.get("/encoded")
async def encoded() -> StreamingResponse:
    return StreamingResponse(rows(3, 40), media_type="text/plain", headers={"content-encoding": "identity"})
