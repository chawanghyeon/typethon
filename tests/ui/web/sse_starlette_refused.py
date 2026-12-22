from fastapi import FastAPI
from sse_starlette import EventSourceResponse

app = FastAPI()


async def ticks():
    yield {"data": "1"}


@app.get("/")
async def feed():
    return EventSourceResponse(ticks())
