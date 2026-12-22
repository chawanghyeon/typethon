from dataclasses import dataclass

from fastapi import FastAPI


@dataclass(frozen=True)
class Item:
    name: str
    price: float


app = FastAPI()


@app.post("/items/")
async def create_item(item: Item) -> Item:
    return item
