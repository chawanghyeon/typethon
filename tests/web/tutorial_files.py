from typing import Annotated

from fastapi import FastAPI, File, UploadFile

app = FastAPI()


@app.post("/files/")
async def create_file(file: Annotated[bytes, File()]):
    return {"file_size": len(file)}


@app.post("/uploadfile/")
async def create_upload_file(file: UploadFile):
    return {"filename": file.filename}


@app.post("/old-files/")
async def create_old_file(file: bytes = File()):
    return {"file_size": len(file)}


@app.post("/optional-files/")
async def create_optional_file(file: Annotated[bytes | None, File()] = None):
    if not file:
        return {"message": "No file sent"}
    return {"file_size": len(file)}


@app.post("/optional-uploadfile/")
async def create_optional_upload_file(file: UploadFile | None = None):
    if not file:
        return {"message": "No upload file sent"}
    return {"filename": file.filename}


@app.post("/described-files/")
async def create_described_file(file: Annotated[bytes, File(description="A file read as bytes")]):
    return {"file_size": len(file)}


@app.post("/described-uploadfile/")
async def create_described_upload_file(
    file: Annotated[UploadFile, File(description="A file read as UploadFile")],
):
    content = await file.read()
    return {"filename": file.filename, "content_type": file.content_type, "size": len(content)}


@app.post("/old-uploadfile/")
async def create_old_upload_file(file: UploadFile = File(description="An upload")):
    contents = await file.read()
    return {"filename": file.filename, "text": contents.decode()}
