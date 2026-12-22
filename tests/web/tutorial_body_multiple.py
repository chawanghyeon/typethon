from typing import Annotated

from fastapi import Body, FastAPI, Path
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tax: float | None = None


class User(BaseModel):
    username: str
    full_name: str | None = None


@app.put("/mixed/{item_id}")
async def update_mixed(
    item_id: Annotated[int, Path(title="The ID of the item to get", ge=0, le=1000)],
    q: str | None = None,
    item: Item | None = None,
):
    if item:
        return {"item_id": item_id, "q": q, "item": item}
    return {"item_id": item_id, "q": q}


@app.put("/multiple/{item_id}")
async def update_multiple(item_id: int, item: Item, user: User):
    return {"item_id": item_id, "item": item, "user": user}


@app.put("/singular/{item_id}")
async def update_singular(
    item_id: int, item: Item, user: User, importance: Annotated[int, Body()], q: str | None = None
):
    return {"item_id": item_id, "item": item, "user": user, "importance": importance, "q": q}


@app.put("/embed/{item_id}")
async def update_embed(item_id: int, item: Annotated[Item, Body(embed=True)]):
    return {"item_id": item_id, "item": item}


@app.put("/old-singular/{item_id}")
async def update_old_singular(item_id: int, item: Item, user: User, importance: int = Body()):
    return {"item_id": item_id, "item": item, "user": user, "importance": importance}


@app.put("/old-embed/{item_id}")
async def update_old_embed(item_id: int, item: Item = Body(embed=True)):
    return {"item_id": item_id, "item": item}


@app.put("/old-optional-single/{item_id}")
async def update_old_optional(item_id: int, importance: int = Body(default=5), note: str | None = Body(default=None)):
    return {"item_id": item_id, "importance": importance, "note": note}
