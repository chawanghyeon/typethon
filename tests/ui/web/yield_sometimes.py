from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI

app = FastAPI()


def session(name: str = "") -> Iterator[str]:
    if name:
        yield name


def twice() -> Iterator[str]:
    yield "a"
    yield "b"


@app.get("/")
async def read(db: Annotated[str, Depends(session)]) -> dict[str, str]:
    return {"db": db}


@app.get("/twice")
async def again(db: Annotated[str, Depends(twice)]) -> dict[str, str]:
    return {"db": db}
