from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tax: float | None = None


@app.post("/items/")
async def create_item(item: Item):
    return item


@app.post("/items/total")
async def create_item_with_tax(item: Item):
    if item.tax is not None:
        price_with_tax = item.price + item.tax
        return {"name": item.name, "price_with_tax": price_with_tax}
    return {"name": item.name, "price_with_tax": item.price}


@app.put("/items/{item_id}")
async def update_item(item_id: int, item: Item):
    return {"item_id": item_id, "item": item}


@app.put("/items/{item_id}/query")
async def update_item_query(item_id: int, item: Item, q: str | None = None):
    if q:
        return {"item_id": item_id, "name": item.name, "q": q}
    return {"item_id": item_id, "name": item.name}


@app.post("/sync-items/")
def create_sync_item(item: Item) -> Item:
    return item


@app.post("/list-items/")
async def create_items(items: list[Item]):
    return {"count": len(items), "names": [i.name for i in items]}
