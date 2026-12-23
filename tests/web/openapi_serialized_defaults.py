from typing import Annotated

from fastapi import FastAPI
from pydantic import BaseModel, PlainSerializer

app = FastAPI()


def cents(value: float) -> str:
    return f"{value:.2f}"


def loud(value: str) -> str:
    return value.strip().upper() + "!"


class Item(BaseModel):
    size: Annotated[int, PlainSerializer(str, return_type=str)]
    price: Annotated[float, PlainSerializer(cents, return_type=str)] = 0.5
    name: Annotated[str, PlainSerializer(loud)] = " a "


@app.get("/item")
async def item() -> Item:
    return Item(size=3)


@app.post("/item")
async def create(item: Item) -> str:
    return item.name
