from typing import Annotated

from fastapi import FastAPI, Form, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

app = FastAPI()


class Note(BaseModel):
    text: str = "none"
    lines: list[str] = []


class Strict(BaseModel):
    model_config = {"extra": "forbid"}

    text: str = "none"


@app.exception_handler(RequestValidationError)
async def refused(request: Request, exc: RequestValidationError) -> PlainTextResponse:
    message = "refused:"
    for error in exc.errors():
        message += f" {error['type']}"
    return PlainTextResponse(message, status_code=400)


@app.post("/one/")
async def one(text: Annotated[str, Form()] = "none") -> dict[str, str]:
    return {"text": text}


@app.post("/maybe/")
async def maybe(text: Annotated[str | None, Form()] = None) -> dict[str, str]:
    return {"text": text or "none"}


@app.post("/count/")
async def count(text: Annotated[int, Form()] = 0) -> dict[str, int]:
    return {"text": text}


@app.post("/many/")
async def many(lines: Annotated[list[str], Form()]) -> dict[str, int]:
    return {"lines": len(lines)}


@app.post("/note/")
async def note(given: Annotated[Note, Form()]) -> Note:
    return given


@app.post("/strict/")
async def strict(given: Annotated[Strict, Form()]) -> Strict:
    return given
