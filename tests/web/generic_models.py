from typing import Generic, TypeVar

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()

T = TypeVar("T")


class Item(BaseModel):
    name: str
    price: float = 1.0


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int


@app.get("/items", response_model=Page[Item])
async def list_items() -> Page[Item]:
    return Page[Item](items=[Item(name="a"), Item(name="b", price=2.5)], total=2)


@app.post("/items", response_model=Page[Item])
async def echo(page: Page[Item]) -> Page[Item]:
    return page


@app.get("/numbers")
async def numbers() -> Page[int]:
    return Page[int](items=[1, 2, 3], total=3)
