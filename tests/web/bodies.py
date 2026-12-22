from typing import Annotated

from fastapi import Body, FastAPI
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tax: float | None = None


class Note(BaseModel):
    text: str
    pinned: bool = False
    rank: int = 0


@app.post("/items/")
async def create_item(item: Item) -> Item:
    return item


@app.post("/items/{item_id}/total")
async def total(item_id: int, item: Item, q: str | None = None) -> dict[str, float]:
    return {"total": item.price + (item.tax or 0.0)}


@app.put("/items/{item_id}")
async def update_item(item_id: int, item: Item) -> dict[str, str]:
    return {"item_id": str(item_id), "name": item.name, "description": item.description or ""}


@app.post("/notes/")
async def create_note(note: Note) -> Note:
    return note


@app.post("/optional-body/")
async def optional_body(note: Note | None = None) -> dict[str, str]:
    return {"text": note.text if note else "no note"}


@app.post("/scalar-body/")
async def scalar_body(count: Annotated[int, Body()], label: Annotated[str, Body()]) -> dict[str, str]:
    return {"count": str(count), "label": label}


@app.post("/list-body/")
async def list_body(numbers: list[int]) -> dict[str, int]:
    return {"sum": sum(numbers), "count": len(numbers)}
