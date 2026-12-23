from typing import Annotated, Literal, TypeAlias

from fastapi import FastAPI, Query

Order: TypeAlias = Literal["up", "down"]
app = FastAPI()

fake_items_db = [{"item_name": "Foo"}, {"item_name": "Bar"}, {"item_name": "Baz"}]


@app.get("/items/")
async def read_items(skip: int = 0, limit: int = 10):
    return fake_items_db[skip : skip + limit]


@app.get("/items/{item_id}")
async def read_item(item_id: str, q: str | None = None):
    if q:
        return {"item_id": item_id, "q": q}
    return {"item_id": item_id}


@app.get("/conversion/{item_id}")
async def read_conversion(item_id: str, q: str | None = None, short: bool = False):
    item = {"item_id": item_id}
    if q:
        item.update({"q": q})
    if not short:
        item.update({"description": "This is an amazing item that has a long description"})
    return item


@app.get("/users/{user_id}/items/{item_id}")
async def read_user_item(user_id: int, item_id: str, q: str | None = None, short: bool = False):
    item = {"item_id": item_id, "owner": str(user_id)}
    if q:
        item.update({"q": q})
    if not short:
        item.update({"description": "This is an amazing item that has a long description"})
    return item


@app.get("/required/{item_id}")
async def read_required(item_id: str, needy: str):
    item = {"item_id": item_id, "needy": needy}
    return item


@app.get("/mixed/{item_id}")
async def read_mixed(item_id: str, needy: str, skip: int = 0, limit: int | None = None):
    return {"item_id": item_id, "needy": needy, "skip": skip, "limit": limit}


@app.get("/unions")
async def read_unions(a: int | None = None, b: float | None = None, c: bool | None = None):
    return {"a": a, "b": b, "c": c}


@app.get("/sorted")
async def read_sorted(q: str | None = None, order: Literal["up", "down"] | None = None):
    return {"q": q, "order": order}


@app.get("/aliased")
async def read_aliased(orders: Annotated[list[Order], Query()] = [], first: Order = "up") -> dict[str, list[Order]]:
    return {"orders": orders, "first": [first]}
