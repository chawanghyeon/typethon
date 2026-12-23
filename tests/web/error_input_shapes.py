from enum import Enum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

app = FastAPI()


class Level(Enum):
    low = 1
    high = 2


class Item(BaseModel):
    name: str


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError) -> PlainTextResponse:
    return PlainTextResponse(f"{exc.errors()}", status_code=422)


@app.post("/items")
async def make(item: Item) -> Item:
    return item


@app.get("/level")
async def level(level: Level) -> dict[str, str]:
    return {"level": level.name}
