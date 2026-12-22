from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tax: float = 10.5
    tags: list[str] = []


class UserIn(BaseModel):
    username: str
    password: str
    email: str
    full_name: str | None = None


class UserOut(BaseModel):
    username: str
    email: str
    full_name: str | None = None


class BaseUser(BaseModel):
    username: str
    email: str
    full_name: str | None = None


class UserInput(BaseUser):
    password: str


items = {
    "foo": Item(name="Foo", price=50.2),
    "bar": Item(name="Bar", description="The bartenders", price=62.0, tax=20.2),
    "baz": Item(name="Baz", description="There goes my baz", price=50.2, tax=10.5),
}


@app.post("/items/", response_model=Item)
async def create_item(item: Item):
    return item


@app.post("/typed-items/")
async def create_typed_item(item: Item) -> Item:
    return item


@app.get("/items/")
async def read_items() -> list[Item]:
    return [
        Item(name="Portal Gun", price=42.0),
        Item(name="Plumbus", price=32.0),
    ]


@app.get("/model-list/", response_model=list[Item])
async def read_model_list():
    return [Item(name="Portal Gun", price=42.0), Item(name="Plumbus", price=32.0)]


@app.post("/user/", response_model=UserOut)
async def create_user(user: UserIn):
    return user


@app.post("/user-typed/")
async def create_user_typed(user: UserInput) -> BaseUser:
    return user


@app.post("/user-remodeled/", response_model=BaseUser)
async def create_user_remodeled(user: UserInput) -> UserInput:
    return user


@app.get("/items/{item_id}/unset", response_model=Item, response_model_exclude_unset=True)
async def read_item_unset(item_id: str):
    return items[item_id]


@app.get("/items/{item_id}/defaults", response_model=Item, response_model_exclude_defaults=True)
async def read_item_defaults(item_id: str):
    return items[item_id]


@app.get("/items/{item_id}/none", response_model=Item, response_model_exclude_none=True)
async def read_item_none(item_id: str):
    return items[item_id]


@app.get("/items/{item_id}/name", response_model=Item, response_model_include={"name", "description"})
async def read_item_name(item_id: str):
    return items[item_id]


@app.get("/items/{item_id}/public", response_model=Item, response_model_exclude={"tax"})
async def read_item_public(item_id: str):
    return items[item_id]


@app.get("/portal")
async def get_portal(teleport: bool = False) -> Response:
    if teleport:
        return RedirectResponse(url="https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    return JSONResponse(content={"message": "Here's your interdimensional portal."})


@app.get("/teleport")
async def get_teleport() -> RedirectResponse:
    return RedirectResponse(url="https://www.youtube.com/watch?v=dQw4w9WgXcQ")


@app.get("/floats")
async def read_floats() -> dict[str, float]:
    return {"foo": 2.3, "bar": 3.4}
