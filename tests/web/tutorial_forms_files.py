from typing import Annotated

from fastapi import FastAPI, File, Form, UploadFile

app = FastAPI()


@app.post("/files/")
async def create_file(
    file: Annotated[bytes, File()],
    fileb: Annotated[UploadFile, File()],
    token: Annotated[str, Form()],
):
    return {
        "file_size": len(file),
        "token": token,
        "fileb_content_type": fileb.content_type,
    }


@app.post("/old-files/")
async def create_old_file(
    file: bytes = File(),
    fileb: UploadFile = File(),
    token: str = Form(),
):
    return {
        "file_size": len(file),
        "token": token,
        "fileb_content_type": fileb.content_type,
    }


@app.post("/optional/")
async def create_optional(
    token: Annotated[str, Form()],
    note: Annotated[str | None, Form()] = None,
    file: UploadFile | None = None,
):
    return {"token": token, "note": note, "file": file.filename if file else None}
