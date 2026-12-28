from collections.abc import AsyncIterable

from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel

app = FastAPI()


class Animal(BaseModel):
    name: str
    legs: int = 4


class Dog(Animal):
    tricks: list[str]


class Stone(BaseModel):
    weight: float


def picked(kind: str) -> Animal:
    if kind == "dog":
        return Dog(name="Rex", tricks=["sit", "roll"])
    return Animal(name="Tom")


def thing(kind: str) -> Animal | Stone:
    if kind == "stone":
        return Stone(weight=2.5)
    return Animal(name="Tom")


@app.get("/animals/{kind}", response_class=EventSourceResponse)
async def animals(kind: str) -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data=picked(kind))


@app.get("/things/{kind}", response_class=EventSourceResponse)
async def things(kind: str) -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data=thing(kind))
