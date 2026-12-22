from typing import Annotated

from fastapi import Body, FastAPI
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str


@app.put("/items/{item_id}")
async def update_item(item_id: int, item: Annotated[Item, Body(openapi_examples=[{"name": "Foo"}])]) -> Item:
    return item
