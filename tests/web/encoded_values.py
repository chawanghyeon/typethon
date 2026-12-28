from pathlib import Path
from typing import TypeVar

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel

app = FastAPI()

T = TypeVar("T")


class Item(BaseModel):
    name: str


ITEMS: dict[int, Item] = {1: Item(name="pen"), 20: Item(name="cup")}


def wrapped(data: T) -> JSONResponse:
    return JSONResponse({"data": data})


@app.exception_handler(HTTPException)
async def failed(request: Request, exc: HTTPException) -> PlainTextResponse:
    return PlainTextResponse(exc.detail, status_code=exc.status_code)


@app.get("/numbered")
async def numbered() -> JSONResponse:
    return JSONResponse(content=jsonable_encoder(ITEMS))


@app.get("/kept")
async def kept() -> JSONResponse:
    data = jsonable_encoder(ITEMS)
    return JSONResponse(content=data)


@app.get("/place")
async def place() -> JSONResponse:
    return JSONResponse({"place": jsonable_encoder(Path("a/b"))})


@app.get("/wrapped/{name}")
async def wrap(name: str) -> JSONResponse:
    if name == "list":
        return wrapped([1, 2])
    return wrapped(name)


@app.get("/fail")
async def fail() -> str:
    raise HTTPException(status_code=404, detail="no item")
