import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import StreamingResponse

app = FastAPI()


@app.middleware("http")
async def tagged(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    response.headers["x-tagged"] = "yes"
    return response


async def numbers(limit: int) -> AsyncIterator[str]:
    for n in range(limit):
        await asyncio.sleep(0)
        yield f"{n}\n"


@app.get("/numbers")
async def streamed() -> StreamingResponse:
    return StreamingResponse(numbers(3), media_type="text/plain")


@app.get("/slow")
async def slow() -> dict[str, str]:
    try:
        async with asyncio.timeout(0.05):
            await asyncio.sleep(5)
    except TimeoutError:
        return {"state": "timeout"}
    return {"state": "done"}
