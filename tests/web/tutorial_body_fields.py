from typing import Annotated

from fastapi import Body, FastAPI
from pydantic import BaseModel, Field

app = FastAPI()


class Item(BaseModel):
    name: str
    description: str | None = Field(default=None, title="The description of the item", max_length=300)
    price: float = Field(gt=0, description="The price must be greater than zero")
    tax: float | None = None


class Product(BaseModel):
    name: str = Field(min_length=2, max_length=20, examples=["Foo"])
    sku: str = Field(pattern="^[A-Z]{3}-[0-9]{3}$", description="Stock keeping unit")
    quantity: int = Field(default=1, ge=0, le=99, title="Quantity")
    ratio: float = Field(default=1.0, multiple_of=0.25, lt=10)
    tags: list[str] = Field(default=[], max_length=3)
    note: str | None = Field(default=None, alias="remark", max_length=5)
    internal: str = Field(default="x", deprecated=True)


@app.put("/items/{item_id}")
async def update_item(item_id: int, item: Annotated[Item, Body(embed=True)]):
    return {"item_id": item_id, "item": item}


@app.put("/old-items/{item_id}")
async def update_old_item(item_id: int, item: Item = Body(embed=True)):
    return {"item_id": item_id, "item": item}


@app.post("/products/")
async def create_product(product: Product):
    return product


@app.post("/products/plain")
async def create_product_plain(product: Product) -> Product:
    return product
