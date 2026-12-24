from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from typethon import borrow

app = FastAPI()


class BaseUser(BaseModel):
    username: str
    email: str
    full_name: str | None = None


class UserIn(BaseUser):
    password: str


class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tax: float = 10.5
    tags: list[str] = []


items = {
    "foo": Item(name="Foo", price=50.2),
    "bar": Item(name="Bar", description="The bartenders", price=62.0, tax=20.2),
    "baz": Item(name="Baz", price=50.2, tax=10.5, tags=[]),
}


def find(item_id: str) -> borrow[Item]:
    if item_id not in items:
        raise HTTPException(status_code=404, detail="Item not found")
    return items[item_id]


@app.post("/user/", response_model=BaseUser)
async def create_user(user: UserIn) -> UserIn:
    return user


@app.post("/user-annotated/")
async def create_user_annotated(user: UserIn) -> BaseUser:
    return user


@app.get("/items/{item_id}", response_model=Item, response_model_exclude_unset=True)
async def read_item(item_id: str) -> Item:
    return find(item_id)


@app.get("/items/{item_id}/name", response_model=Item, response_model_include={"name", "description"})
async def read_item_name(item_id: str) -> Item:
    return find(item_id)


@app.get("/items/{item_id}/public", response_model=Item, response_model_exclude={"tax"})
async def read_item_public(item_id: str) -> Item:
    return find(item_id)


@app.get("/items/{item_id}/compact", response_model=Item, response_model_exclude_none=True)
async def read_item_compact(item_id: str) -> Item:
    return find(item_id)


@app.get("/items/{item_id}/defaults", response_model=Item, response_model_exclude_defaults=True)
async def read_item_defaults(item_id: str) -> Item:
    return find(item_id)


@app.get("/all", response_model=list[Item])
async def read_all() -> list[Item]:
    return [items["foo"], items["bar"]]


@app.get("/prices", response_model=dict[str, float])
async def read_prices() -> dict[str, float]:
    return {key: item.price for key, item in items.items()}


@app.get("/no-model", response_model=None)
async def no_model() -> dict[str, str]:
    return {"free": "form"}
