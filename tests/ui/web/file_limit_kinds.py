from typing import Annotated

from fastapi import FastAPI, File, UploadFile

app = FastAPI()


@app.post("/file")
async def file_name(file: Annotated[UploadFile, File(max_length=100)]) -> str:
    return file.filename or ""


@app.post("/data")
async def data_size(data: Annotated[bytes, File(pattern="a+")]) -> int:
    return len(data)
