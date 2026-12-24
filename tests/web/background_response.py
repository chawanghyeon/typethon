from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.background import BackgroundTask

app = FastAPI()

log: list[str] = []


def record(kind: str, value: int = 0) -> None:
    global log
    log.append(f"{kind}: {value}")


@app.post("/single/{value}")
async def single(value: int) -> PlainTextResponse:
    return PlainTextResponse("queued", background=BackgroundTask(record, "single", value=value))


@app.post("/many")
async def many() -> JSONResponse:
    tasks = BackgroundTasks()
    tasks.add_task(record, "first", 1)
    tasks.add_task(record, "second", value=2)
    return JSONResponse({"queued": 2}, background=tasks)


@app.get("/log")
async def read_log() -> list[str]:
    return log
