from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI

app = FastAPI()
COUNT = 0


def counted() -> Iterator[int]:
    global COUNT
    COUNT += 1
    yield COUNT


def nearest() -> Iterator[list[int]]:
    yield [COUNT]


@app.get("/count")
async def count(order: Annotated[list[int], Depends(nearest)], number: Annotated[int, Depends(counted)]) -> int:
    return number + len(order)
