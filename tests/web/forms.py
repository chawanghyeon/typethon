from typing import Annotated

from fastapi import FastAPI, File, Form, UploadFile
from pydantic import BaseModel

app = FastAPI()


class Profile(BaseModel):
    username: str
    age: int = 0


@app.post("/login/")
async def login(username: Annotated[str, Form()], password: Annotated[str, Form()]) -> dict[str, str]:
    return {"username": username, "password_length": str(len(password))}


@app.post("/optional-form/")
async def optional_form(
    name: Annotated[str, Form()], age: Annotated[int, Form(ge=0)] = 1, note: Annotated[str | None, Form()] = None
) -> dict[str, str]:
    return {"name": name, "age": str(age), "note": note or "none"}


@app.post("/form-model/")
async def form_model(profile: Annotated[Profile, Form()]) -> Profile:
    return profile


@app.post("/files/")
async def create_file(file: Annotated[bytes, File()]) -> dict[str, int]:
    return {"file_size": len(file)}


@app.post("/uploadfile/")
async def create_upload_file(file: UploadFile) -> dict[str, str]:
    content = await file.read()
    return {"filename": file.filename or "", "content_type": file.content_type or "", "size": str(len(content))}


@app.post("/mixed/")
async def mixed(
    file: Annotated[bytes, File()], token: Annotated[str, Form()], fileb: UploadFile | None = None
) -> dict[str, str]:
    return {"size": str(len(file)), "token": token, "second": fileb.filename or "" if fileb else "none"}
