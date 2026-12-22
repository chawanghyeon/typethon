from typing import Annotated

from fastapi import FastAPI, Form

app = FastAPI()


@app.post("/login/")
async def login(username: Annotated[str, Form()], password: Annotated[str, Form()]):
    return {"username": username}


@app.post("/old-login/")
async def old_login(username: str = Form(), password: str = Form()):
    return {"username": username}


@app.post("/validated/")
async def validated(
    username: Annotated[str, Form(min_length=3, max_length=10, pattern="^[a-z]+$")],
    age: Annotated[int, Form(ge=0, le=150)] = 18,
    note: Annotated[str | None, Form(description="A free note")] = None,
    tags: Annotated[list[str], Form()] = [],
):
    return {"username": username, "age": age, "note": note, "tags": tags}


@app.post("/old-validated/")
async def old_validated(
    username: str = Form(min_length=3),
    age: int = Form(default=18, ge=0),
    note: str | None = Form(default=None),
):
    return {"username": username, "age": age, "note": note}
