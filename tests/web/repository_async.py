from typing import Annotated, Self

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from typethon import borrow, inout

app = FastAPI()


class ItemBase(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    price: float = Field(ge=0)


class Item(ItemBase):
    id: int


class Repo:
    def __init__(self) -> None:
        self._items: dict[int, Item] = {}
        self._next: int = 1

    async def add(self: inout[Self], data: ItemBase) -> borrow[Item]:
        item = Item(id=self._next, name=data.name, price=data.price)
        self._next += 1
        key = item.id
        self._items[key] = item
        item = self._items[key]
        return item

    async def get(self, item_id: int) -> borrow[Item | None]:
        return self._items.get(item_id)

    async def delete(self: inout[Self], item_id: int) -> bool:
        return self._items.pop(item_id, None) is not None


repo = Repo()


def get_repo() -> borrow[Repo]:
    global repo
    return repo


RepoDep = Annotated[Repo, Depends(get_repo)]


@app.post("/items", status_code=201)
async def create(data: ItemBase, repo: inout[RepoDep]) -> Item:
    item = await repo.add(data)
    return item


@app.get("/items/{item_id}")
async def show(item_id: int, repo: RepoDep) -> Item:
    item = await repo.get(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="not found")
    return item


@app.delete("/items/{item_id}")
async def remove(item_id: int, repo: inout[RepoDep]) -> dict[str, bool]:
    return {"deleted": await repo.delete(item_id)}
