import asyncio

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    id: int
    name: str
    price: float
    tags: list[str] = []


catalog = [Item(id=i, name=f"item {i}", price=i * 1.5, tags=["a", "b"]) for i in range(100)]


@app.get("/plain")
async def plain() -> dict[str, str]:
    return {"message": "hello"}


@app.get("/items/{item_id}")
async def read_item(item_id: int, q: str | None = None) -> dict[str, str]:
    return {"item_id": str(item_id), "q": q or ""}


@app.post("/items")
async def create_item(item: Item) -> Item:
    return item


@app.get("/catalog")
async def read_catalog() -> list[Item]:
    return catalog


@app.get("/yield")
async def yielding() -> dict[str, str]:
    await asyncio.sleep(0)
    return {"status": "ok"}
