from typing import Annotated

from fastapi import FastAPI, Form, UploadFile

app = FastAPI()


@app.post("/file")
async def take(file: UploadFile) -> dict[str, str | None]:
    return {"name": file.filename}


@app.post("/pair")
async def pair(a: Annotated[str, Form()] = "none", b: Annotated[str, Form()] = "none") -> dict[str, str]:
    return {"a": a, "b": b}
