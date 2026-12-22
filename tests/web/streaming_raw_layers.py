import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import StreamingResponse

app = FastAPI()

seen: list[str] = []


@app.middleware("http")
async def stamped(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    response.headers["x-layer"] = "yes"
    return response


async def pulses(limit: int) -> AsyncIterator[str]:
    sent = 0
    try:
        while sent < limit:
            seen.append(f"pulse {sent}")
            yield f"pulse {sent}\n"
            sent += 1
            await asyncio.sleep(0.2)
    finally:
        seen.append("closed")


async def cracked() -> AsyncIterator[str]:
    yield "head\n"
    await asyncio.sleep(0.05)
    raise ValueError("snap")


@app.get("/pulses/{limit}")
async def pulses_route(limit: int) -> StreamingResponse:
    return StreamingResponse(pulses(limit), media_type="text/plain")


@app.get("/cracked")
async def cracked_route() -> StreamingResponse:
    return StreamingResponse(cracked(), media_type="text/plain")


@app.get("/seen")
async def seen_route() -> list[str]:
    return seen
