import asyncio
from collections.abc import AsyncIterator, Iterator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from typethon import inout

app = FastAPI()
log: list[str] = []


class Counter:
    def __init__(self) -> None:
        self.count: int = 0


def note(text: str) -> None:
    global log
    log.append(text)


async def slow_note(text: str) -> None:
    global log
    log.append(f"{text} starts")
    await asyncio.sleep(0.05)
    log.append(f"{text} ends")


def broken_note(text: str) -> None:
    global log
    log.append(text)
    if text == "broken task":
        raise ValueError(text)


def database() -> Iterator[str]:
    global log
    log.append("open")
    try:
        yield "db"
    finally:
        log.append("close")


async def commit(kind: str = "good") -> AsyncIterator[str]:
    global log
    yield kind
    log.append(f"commit {kind}")
    if kind == "conflict":
        raise HTTPException(409, "conflict")
    if kind == "failed":
        raise RuntimeError("commit failed")


def early() -> Iterator[str]:
    global log
    yield "early"
    log.append("early end")


def early_failure(kind: str = "good") -> Iterator[str]:
    global log
    yield kind
    log.append("early check")
    if kind == "conflict":
        raise HTTPException(409, "conflict before the answer")


def counter() -> Counter:
    return Counter()


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    global log
    log.append(f"handled {exc.status_code}")
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)


@app.get("/run")
async def run(db: Annotated[str, Depends(database)], tasks: BackgroundTasks) -> dict[str, str]:
    global log
    tasks.add_task(note, "task")
    log.append("handler")
    return {"db": db}


@app.get("/run-slowly")
def run_slowly(db: Annotated[str, Depends(database)], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(slow_note, "slow task")
    tasks.add_task(note, "second task")
    return {"db": db}


@app.get("/run-response")
async def run_response(db: Annotated[str, Depends(database)]) -> Response:
    tasks = BackgroundTasks()
    tasks.add_task(note, "response task")
    return Response(db, media_type="text/plain", background=tasks)


@app.get("/run-broken")
async def run_broken(db: Annotated[str, Depends(database)], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(broken_note, "broken task")
    return {"db": db}


@app.get("/commit", status_code=201)
async def committed(kind: Annotated[str, Depends(commit)], response: Response) -> dict[str, str]:
    response.headers["x-kind"] = kind
    return {"kind": kind}


@app.get("/early")
async def ends_early(
    db: Annotated[str, Depends(database)],
    first: Annotated[str, Depends(early, scope="function")],
    tasks: BackgroundTasks,
) -> dict[str, str]:
    tasks.add_task(note, "task")
    return {"db": db, "first": first}


@app.get("/early-only")
async def early_only(first: Annotated[str, Depends(early, scope="function")], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(note, "task")
    return {"first": first}


@app.get("/early-check")
async def early_check(
    db: Annotated[str, Depends(database)], kind: Annotated[str, Depends(early_failure, scope="function")]
) -> dict[str, str]:
    return {"db": db, "kind": kind}


@app.get("/both-scopes")
async def both_scopes(
    late: Annotated[str, Depends(early)], first: Annotated[str, Depends(early, scope="function")]
) -> dict[str, str]:
    return {"late": late, "first": first}


@app.get("/one-object")
async def one_object(
    a: inout[Annotated[Counter, Depends(counter)]], b: Annotated[Counter, Depends(counter)]
) -> dict[str, int]:
    a.count += 1
    return {"count": b.count}


@app.get("/two-objects")
async def two_objects(
    a: inout[Annotated[Counter, Depends(counter)]], b: Annotated[Counter, Depends(counter, use_cache=False)]
) -> dict[str, int]:
    a.count += 1
    return {"count": b.count}


@app.get("/log")
async def read_log() -> list[str]:
    global log
    found = log.copy()
    log.clear()
    return found
