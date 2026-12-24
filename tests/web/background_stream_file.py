from collections.abc import Iterator

from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import FileResponse, StreamingResponse

app = FastAPI()
LOG: list[str] = []


def note(message: str, times: int = 1) -> None:
    global LOG
    for _ in range(times):
        LOG.append(message)


@app.get("/send/{who}")
async def send(who: str, tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(note, who, times=2)
    tasks.add_task(note, "done")
    return {"queued": who}


@app.get("/log")
async def log() -> list[str]:
    return LOG


def chunks(n: int) -> Iterator[str]:
    for i in range(n):
        yield "line " + str(i) + "\n"


@app.get("/stream/{n}")
async def stream(n: int) -> StreamingResponse:
    return StreamingResponse(chunks(n), media_type="text/plain")


@app.get("/file")
async def file() -> FileResponse:
    return FileResponse("tests/web/data/notes.txt", filename="notes.txt")


@app.get("/plain")
async def plain() -> FileResponse:
    return FileResponse("tests/web/data/notes.txt")


@app.get("/download")
async def download() -> FileResponse:
    return FileResponse(
        "tests/web/data/notes.txt",
        status_code=201,
        media_type="text/markdown",
        filename="n\u00e4mes 1.txt",
        content_disposition_type="inline",
        headers={"x-kind": "file"},
    )


@app.get("/missing-file")
async def missing_file() -> FileResponse:
    return FileResponse("tests/web/data/none.txt")
