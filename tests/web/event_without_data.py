from collections.abc import AsyncIterable

from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    price: float


def lookup(name: str) -> Item | None:
    if name == "pen":
        return Item(name=name, price=1.5)
    return None


def word(name: str) -> str | None:
    return name.upper() if name == "pen" else None


@app.get("/models/{name}", response_class=EventSourceResponse)
async def models(name: str) -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data=lookup(name), event="found", id="1")


@app.get("/words/{name}", response_class=EventSourceResponse)
async def words(name: str) -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data=word(name), event="word", id="2")
