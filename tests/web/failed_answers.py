from datetime import timedelta
from typing import Any

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, computed_field

app = FastAPI()


class Item(BaseModel):
    name: str
    price: float
    note: str | None = None


class Ratio(BaseModel):
    a: int
    b: int

    @computed_field
    @property
    def whole(self) -> int:
        return self.a // self.b


@app.post("/count")
async def count(data: dict[str, Any]) -> dict[str, int]:
    return {"n": len(data["a"])}


@app.post("/items")
async def make(item: Item) -> Item:
    return item


@app.get("/bad", response_model=Item, response_model_exclude_none=True)
async def bad() -> dict[str, Any]:
    return {"name": "x"}


@app.get("/good")
async def good() -> Item:
    return Item(name="a", price=1.0)


@app.get("/ratio/{b}")
async def ratio(b: int) -> Ratio:
    return Ratio(a=1, b=b)


@app.get("/wait")
async def wait() -> JSONResponse:
    return JSONResponse(content=jsonable_encoder({"wait": timedelta(seconds=90)}))
