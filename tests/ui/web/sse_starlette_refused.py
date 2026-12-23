from collections.abc import AsyncIterator
from fastapi import FastAPI
from sse_starlette import EventSourceResponse

app = FastAPI()


async def ticks() -> AsyncIterator[dict[str, str]]:
    yield {"data": "1"}


@app.get("/")
async def feed():
    return EventSourceResponse(ticks())
