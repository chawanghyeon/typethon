from typing import Annotated

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse

app = FastAPI()


@app.exception_handler(RequestValidationError)
async def refused(request: Request, exc: RequestValidationError) -> PlainTextResponse:
    lines: list[str] = []
    for error in exc.errors():
        place = "/".join(str(part) for part in error["loc"])
        lines.append(f"{place} | {error['type']} | {error['msg']}")
    return PlainTextResponse("\n".join(lines), status_code=422)


@app.post("/data")
async def data_size(data: Annotated[bytes, File(min_length=2, max_length=5)]) -> dict[str, int]:
    return {"size": len(data)}


@app.post("/single")
async def single(data: Annotated[bytes | None, File(min_length=1, max_length=1)] = None) -> dict[str, int]:
    return {"size": -1 if data is None else len(data)}


@app.post("/files")
async def file_names(files: Annotated[list[UploadFile], File(min_length=2, max_length=3)]) -> list[str]:
    return [file.filename or "" for file in files]


@app.post("/parts")
async def part_sizes(parts: Annotated[list[bytes], File(max_length=2)]) -> list[int]:
    return [len(part) for part in parts]


@app.post("/one")
async def one_name(file: UploadFile) -> str:
    return file.filename or ""
