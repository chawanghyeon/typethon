from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str | None = None
    description: str | None = None
    price: float | None = None
    tax: float = 10.5
    tags: list[str] = []


items: dict[str, Item] = {
    "foo": Item(name="Foo", price=50.2),
    "bar": Item(name="Bar", description="The bartenders", price=62.0, tax=20.2),
    "baz": Item(name="Baz", description=None, price=50.2, tax=10.5, tags=["a", "b"]),
}
fake_db: dict[str, Item] = {}


@app.get("/items/{item_id}", response_model=Item)
async def read_item(item_id: str) -> Item:
    return items[item_id]


@app.put("/items/{item_id}", response_model=Item)
async def update_item(item_id: str, item: Item) -> Item:
    global items
    update_item_encoded = jsonable_encoder(item)
    items[item_id] = update_item_encoded
    return item


@app.put("/store/{id}")
async def store(id: str, item: Item) -> dict[str, int]:
    global fake_db
    fake_db[id] = jsonable_encoder(item)
    return {"stored": len(fake_db)}


@app.get("/store/{id}")
async def stored(id: str) -> Item:
    return fake_db[id]


@app.post("/echo/")
async def echo(item: Item) -> JSONResponse:
    return JSONResponse(content=jsonable_encoder(item))


@app.post("/echo-twice/")
async def echo_twice(item: Item) -> JSONResponse:
    first = jsonable_encoder(item)
    second = jsonable_encoder(item)
    return JSONResponse(content={"first": first, "second": second})


@app.get("/all/")
async def read_all() -> JSONResponse:
    return JSONResponse(content=jsonable_encoder(items))
