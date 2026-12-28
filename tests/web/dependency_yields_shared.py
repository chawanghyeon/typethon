from collections.abc import AsyncIterator, Iterator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, Request, Response

app = FastAPI()
log: list[str] = []


def note(name: str) -> None:
    global log
    log.append(f"task {name}")


async def session(tasks: BackgroundTasks) -> AsyncIterator[str]:
    global log
    tasks.add_task(note, "before the yield")
    try:
        yield "session"
    finally:
        log.append("close")
        tasks.add_task(note, "after the yield")


def marked(request: Request, response: Response) -> Iterator[str]:
    global log
    response.headers["x-mark"] = "yes"
    yield request.url.path
    log.append(f"end of {request.url.path}")


@app.get("/run")
async def run(found: Annotated[str, Depends(session)], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(note, "handler")
    return {"found": found}


@app.get("/mark")
async def mark(path: Annotated[str, Depends(marked)], response: Response) -> dict[str, str]:
    response.headers["x-handler"] = "yes"
    return {"path": path}


@app.get("/log")
async def read_log() -> list[str]:
    global log
    found = log.copy()
    log.clear()
    return found
