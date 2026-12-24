from collections.abc import Iterator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["https://example.com"])
log: list[str] = []


def note(text: str) -> None:
    global log
    log.append(text)


def database(kind: str = "good") -> Iterator[str]:
    global log
    yield kind
    log.append(f"close {kind}")
    if kind == "failed":
        raise RuntimeError("commit failed")


@app.middleware("http")
async def named(request: Request, call_next: RequestResponseEndpoint) -> Response:
    response = await call_next(request)
    response.headers["x-layer"] = "named"
    return response


@app.get("/run")
async def run(db: Annotated[str, Depends(database)], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(note, "task")
    return {"db": db}


@app.get("/save")
def save(db: Annotated[str, Depends(database)]) -> dict[str, str]:
    return {"db": db}


@app.get("/log")
async def read_log() -> list[str]:
    global log
    found = log.copy()
    log.clear()
    return found
