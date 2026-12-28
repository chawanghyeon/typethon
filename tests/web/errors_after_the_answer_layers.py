from collections.abc import Awaitable, Callable

from fastapi import BackgroundTasks, FastAPI, Request, Response
from fastapi.responses import JSONResponse

app = FastAPI()
sub = FastAPI()
log: list[str] = []


def note(text: str) -> None:
    global log
    log.append(text)


@app.middleware("http")
async def stamped(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    response.headers["x-layer"] = "yes"
    return response


@app.exception_handler(Exception)
async def failed(request: Request, exc: Exception) -> JSONResponse:
    note(f"failed {exc}")
    return JSONResponse({"failed": str(exc)}, status_code=500)


@sub.exception_handler(Exception)
async def sub_failed(request: Request, exc: Exception) -> JSONResponse:
    note(f"sub failed {exc}")
    return JSONResponse({"sub": str(exc)}, status_code=500)


def work(kind: str) -> None:
    note(f"work {kind}")
    if kind == "value":
        raise ValueError(kind)


@app.get("/work/{kind}")
async def run(kind: str, tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(work, kind)
    return {"kind": kind}


@app.get("/now")
async def now() -> dict[str, str]:
    raise ValueError("now")


@app.get("/log")
async def read_log() -> list[str]:
    global log
    found = log.copy()
    log.clear()
    return found


@sub.get("/broken")
async def broken() -> dict[str, str]:
    raise ValueError("broken")


app.mount("/sub", sub)
