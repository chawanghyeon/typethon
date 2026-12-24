from collections.abc import AsyncIterator, Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

app = FastAPI()
log: list[str] = []


class OwnerError(Exception):
    pass


def swallows() -> Iterator[str]:
    global log
    try:
        yield "s"
    except ValueError as e:
        log.append(f"swallowed {e}")


async def translates(name: str = "ann") -> AsyncIterator[str]:
    global log
    try:
        yield name
    except OwnerError as e:
        raise HTTPException(status_code=400, detail=f"Owner error: {e}") from e
    finally:
        log.append("left translates")


def raises_again() -> Iterator[int]:
    global log
    count = 1
    try:
        yield count
    except HTTPException as e:
        log.append(f"saw {e.status_code} {e.detail}")
        raise


@app.get("/swallow/{n}")
async def swallow(n: int, s: Annotated[str, Depends(swallows)]) -> dict[str, str]:
    if n == 0:
        raise ValueError("zero")
    return {"s": s}


@app.get("/translate")
async def translate(name: Annotated[str, Depends(translates)], bad: bool = False) -> dict[str, str]:
    if bad:
        raise OwnerError(name)
    return {"name": name}


@app.get("/again/{n}")
def again(n: int, count: Annotated[int, Depends(raises_again)], name: Annotated[str, Depends(translates)]) -> str:
    if n > count:
        raise HTTPException(status_code=409, detail={"n": n, "owner": name})
    return name


@app.get("/log")
async def read_log() -> list[str]:
    return log
