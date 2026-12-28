from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse

app = FastAPI()
log: list[str] = []


def record(text: str) -> None:
    global log
    log.append(text)


async def audited(case: str, tasks: BackgroundTasks, response: Response) -> AsyncIterator[str]:
    tasks.add_task(record, f"task {case}")
    response.headers["X-Case"] = case
    try:
        yield case
    except LookupError as e:
        raise HTTPException(status_code=404, detail=f"no {e}", headers={"X-Lost": "yes"}) from e
    finally:
        record(f"end {case}")


@app.get("/typed")
async def typed(case: Annotated[str, Depends(audited, scope="function")], fail: bool = False) -> str:
    if fail:
        raise LookupError(case)
    return case


@app.get("/own")
async def own_answer(case: Annotated[str, Depends(audited, scope="function")]) -> JSONResponse:
    return JSONResponse({"case": case}, status_code=202, headers={"X-Case": "own"})


@app.get("/log")
async def read_log() -> list[str]:
    return log
