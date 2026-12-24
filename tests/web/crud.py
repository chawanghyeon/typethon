from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI()


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    price: float = Field(ge=0)
    tags: list[str] = []


class ItemPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=20)
    price: float | None = Field(default=None, ge=0)
    tags: list[str] | None = None


class Item(BaseModel):
    id: int
    name: str
    price: float
    tags: list[str] = []


db: dict[int, Item] = {}
counter: list[int] = [0]


def not_found(item_id: int) -> HTTPException:
    return HTTPException(status_code=404, detail=f"Item {item_id} not found")


@app.post("/items/", status_code=status.HTTP_201_CREATED)
async def create_item(item: ItemIn) -> Item:
    global counter
    global db
    for existing in db.values():
        if existing.name == item.name:
            raise HTTPException(status_code=409, detail="Item exists")
    counter[0] += 1
    created = Item(id=counter[0], name=item.name, price=item.price, tags=item.tags)
    key = created.id
    db[key] = created
    created = db[key]
    return created


@app.get("/items/")
async def list_items(skip: int = 0, limit: int = 10, tag: str | None = None) -> list[Item]:
    found = [item for item in db.values() if tag is None or tag in item.tags]
    return found[skip : skip + limit]


@app.get("/items/{item_id}")
async def read_item(item_id: int) -> Item:
    if item_id not in db:
        raise not_found(item_id)
    return db[item_id]


@app.put("/items/{item_id}")
async def replace_item(item_id: int, item: ItemIn) -> Item:
    global db
    if item_id not in db:
        raise not_found(item_id)
    db[item_id] = Item(id=item_id, name=item.name, price=item.price, tags=item.tags)
    return db[item_id]


@app.patch("/items/{item_id}")
async def patch_item(item_id: int, patch: ItemPatch) -> Item:
    global db
    if item_id not in db:
        raise not_found(item_id)
    changes = patch.model_dump(exclude_unset=True)
    stored = db[item_id].model_copy(update=changes)
    db[item_id] = stored
    stored = db[item_id]
    return stored


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(item_id: int) -> None:
    global db
    if item_id not in db:
        raise not_found(item_id)
    del db[item_id]
