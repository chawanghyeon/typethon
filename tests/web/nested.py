from typing import Annotated

from fastapi import Body, FastAPI
from pydantic import BaseModel

app = FastAPI()


class Image(BaseModel):
    url: str
    name: str


class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tags: list[str] = []
    image: Image | None = None
    images: list[Image] | None = None


class Offer(BaseModel):
    name: str
    description: str | None = None
    price: float
    items: list[Item]


class User(BaseModel):
    username: str
    full_name: str | None = None


@app.post("/offers/")
async def create_offer(offer: Offer) -> Offer:
    return offer


@app.post("/images/multiple/")
async def create_multiple_images(images: list[Image]) -> list[Image]:
    return images


@app.post("/index-weights/")
async def create_index_weights(weights: dict[int, float]) -> dict[int, float]:
    return weights


@app.post("/names/")
async def create_names(names: dict[str, list[str]]) -> dict[str, int]:
    return {key: len(value) for key, value in names.items()}


@app.put("/multi/{item_id}")
async def update_item(
    item_id: int, item: Item, user: User, importance: Annotated[int, Body()], q: str | None = None
) -> dict[str, str]:
    return {"item_id": str(item_id), "item": item.name, "user": user.username, "importance": str(importance)}


@app.put("/embed/{item_id}")
async def embed(item_id: int, item: Annotated[Item, Body(embed=True)]) -> Item:
    return item
