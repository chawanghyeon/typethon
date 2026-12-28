from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from starlette.background import BackgroundTask

app = FastAPI()
sub = FastAPI()
log: list[str] = []


def note(text: str) -> None:
    global log
    log.append(text)


@app.exception_handler(LookupError)
async def missing(request: Request, exc: LookupError) -> JSONResponse:
    note(f"lookup {exc}")
    return JSONResponse({"lookup": str(exc)}, status_code=404)


@app.exception_handler(Exception)
async def failed(request: Request, exc: Exception) -> JSONResponse:
    note(f"failed {exc}")
    return JSONResponse({"failed": str(exc)}, status_code=500)


async def session() -> AsyncIterator[str]:
    try:
        yield "session"
    finally:
        note("close")


async def commit() -> AsyncIterator[str]:
    yield "commit"
    raise ValueError("no commit")


def work(kind: str) -> None:
    note(f"work {kind}")
    if kind == "http":
        raise HTTPException(409, kind)
    if kind == "value":
        raise ValueError(kind)


async def lines(kind: str) -> AsyncIterator[str]:
    yield "first\n"
    if kind == "lookup":
        raise LookupError(kind)
    raise ValueError(kind)


@app.get("/work/{kind}")
async def run(kind: str, tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(work, kind)
    tasks.add_task(note, "second")
    return {"kind": kind}


@app.get("/given/{kind}")
def given(kind: str) -> PlainTextResponse:
    return PlainTextResponse(kind, background=BackgroundTask(work, kind))


@app.get("/session/{kind}")
async def run_in_session(kind: str, found: Annotated[str, Depends(session)], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(work, kind)
    return {"found": found}


@app.get("/commit")
async def committed(found: Annotated[str, Depends(commit)]) -> dict[str, str]:
    return {"found": found}


@app.get("/lines/{kind}")
async def read_lines(kind: str) -> StreamingResponse:
    return StreamingResponse(lines(kind), media_type="text/plain")


@app.get("/number/{number}")
async def numbered(number: int, tasks: BackgroundTasks) -> dict[str, int]:
    tasks.add_task(note, "never")
    return {"number": number}


@app.get("/log")
async def read_log() -> list[str]:
    global log
    found = log.copy()
    log.clear()
    return found


@sub.get("/{kind}")
async def broken(kind: str) -> dict[str, str]:
    if kind == "lookup":
        raise LookupError(kind)
    raise ValueError(kind)


app.mount("/sub", sub)
