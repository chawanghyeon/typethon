from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI

app = FastAPI()


def first() -> Iterator[str]:
    yield "first"


def second() -> Iterator[str]:
    yield "second"


@app.get("/")
async def read(a: Annotated[str, Depends(first, scope="function")], b: Annotated[str, Depends(second)]) -> str:
    return a + b
