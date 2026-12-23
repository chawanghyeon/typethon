from typing import Generic, TypeVar

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()
A = TypeVar("A")
B = TypeVar("B")


class Pair(BaseModel, Generic[A, B]):
    """Two values."""

    first: A
    second: B


@app.get("/pair")
async def pair() -> Pair[int, str]:
    return Pair[int, str](first=1, second="a")


@app.get("/lists")
async def lists() -> Pair[list[int], dict[str, float]]:
    return Pair[list[int], dict[str, float]](first=[1], second={"a": 0.5})


@app.get("/maybe")
async def maybe() -> Pair[int | None, bool]:
    return Pair[int | None, bool](first=None, second=True)
