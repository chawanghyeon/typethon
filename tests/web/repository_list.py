import copy
from typing import Annotated, Any, Self

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from typethon import borrow, inout

app = FastAPI()


class ItemBase(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    price: float = Field(ge=0)


class Item(ItemBase):
    id: int
    created_at: int


class Page(BaseModel):
    items: list[Item]
    total: int


class Repo:
    def __init__(self) -> None:
        self._items: dict[int, Item] = {}
        self._next: int = 1

    async def add(self: inout[Self], data: ItemBase) -> borrow[Item]:
        item = Item(id=self._next, name=data.name, price=data.price, created_at=1000 - self._next * 7 % 5)
        self._next += 1
        key = item.id
        self._items[key] = item
        item = self._items[key]
        return item

    async def get(self, item_id: int) -> borrow[Item | None]:
        return self._items.get(item_id)

    async def list(self, q: str | None, limit: int, offset: int) -> tuple[list[Item], int]:
        found = [i for i in self._items.values() if q is None or q.lower() in i.name.lower()]
        found.sort(key=lambda i: i.created_at)
        return copy.deepcopy(found[offset : offset + limit]), len(found)


repo = Repo()


def get_repo() -> borrow[Repo]:
    global repo
    return repo


RepoDep = Annotated[Repo, Depends(get_repo)]


@app.post("/items", status_code=201)
async def create(data: ItemBase, repo: inout[RepoDep]) -> Item:
    item = await repo.add(data)
    return item


@app.get("/items")
async def listing(repo: RepoDep, q: str | None = None, limit: int = 10, offset: int = 0) -> dict[str, Any]:
    if limit < 1 or offset < 0:
        raise HTTPException(status_code=400, detail="bad window")
    items, total = await repo.list(q, limit, offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@app.get("/newest")
async def newest(repo: RepoDep) -> list[Item]:
    items, _ = await repo.list(None, 2, 0)
    return items


@app.get("/page", response_model=Page)
async def paged(repo: RepoDep, limit: int = 2) -> Page:
    items, total = await repo.list(None, limit, 0)
    page = Page(items=items, total=total)
    return page
