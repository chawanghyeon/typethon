from typing import Annotated

from fastapi import FastAPI, File, Form, UploadFile

app = FastAPI()


@app.post("/login")
async def login(
    username: Annotated[str, Form()], password: Annotated[str, Form()], remember: Annotated[bool, Form()] = False
) -> dict[str, str | int]:
    return {"username": username, "length": len(password), "remember": "yes" if remember else "no"}


@app.post("/upload")
async def upload(file: UploadFile, note: Annotated[str, Form()] = "") -> dict[str, str | int]:
    data = await file.read()
    return {"name": file.filename or "", "type": file.content_type or "", "size": len(data), "note": note}


@app.post("/many")
async def many(files: Annotated[list[UploadFile], File()]) -> list[str]:
    return [f.filename or "" for f in files]
