from typing import Annotated

from fastapi import Body, Cookie, FastAPI, Header, Query
from pydantic import BaseModel


class Item(BaseModel):
    name: str
    price: float


class Owner(BaseModel):
    name: str


app = FastAPI(title="Parameters")


@app.get("/items/{item_id}")
async def read_item(
    item_id: int,
    q: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> dict[str, str]:
    found = "none" if q is None else q
    return {"id": str(item_id), "q": found, "limit": str(limit)}


@app.get("/headers")
async def read_headers(
    x_token: Annotated[str, Header()],
    session: Annotated[str | None, Cookie()] = None,
) -> dict[str, str]:
    seen = "none" if session is None else session
    return {"token": x_token, "session": seen}


@app.get("/tags")
async def read_tags(tag: Annotated[list[str], Query(max_length=3)]) -> dict[str, str]:
    return {"count": str(len(tag))}


@app.post("/items")
async def create_item(item: Item, owner: Owner) -> dict[str, str]:
    return {"item": item.name, "owner": owner.name}


@app.put("/embed", status_code=202)
async def embed(item: Annotated[Item, Body(embed=True)]) -> Item:
    return item
