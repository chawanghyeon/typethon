from datetime import date, datetime

from fastapi import FastAPI
from pydantic import HttpUrl

app = FastAPI()


@app.get("/items/{item_id}")
async def item(item_id: int, name: str = "x"):  # noqa: ANN201
    return {item_id: name}


@app.get("/texts/{name}")
async def text(name: str):  # noqa: ANN201
    return {name: 1}


@app.get("/nested/{item_id}")
async def nested(item_id: int):  # noqa: ANN201
    return {"data": {item_id: 1}, "rows": [{item_id: None}]}


@app.get("/flags/{on}")
async def flags(on: bool):  # noqa: ANN201
    return {on: "set"}


@app.get("/first")
async def first():  # noqa: ANN201
    return {1: "one"}


@app.get("/ratio/{part}")
async def ratio(part: float):  # noqa: ANN201
    return {part: "share"}


@app.get("/days/{day}")
async def days(day: date):  # noqa: ANN201
    return {day: "free"}


@app.get("/moments/{at}")
async def moment(at: datetime) -> dict:
    return {at: 1}


@app.get("/links")
async def link(url: HttpUrl):  # noqa: ANN201
    return {url: 1}
