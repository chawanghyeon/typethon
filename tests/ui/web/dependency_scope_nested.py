from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI

app = FastAPI()


def connection() -> Iterator[str]:
    yield "connection"


def session(connected: Annotated[str, Depends(connection, scope="function")]) -> Iterator[str]:
    yield f"session of {connected}"


@app.get("/")
async def read(found: Annotated[str, Depends(session)]) -> str:
    return found
