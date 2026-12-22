from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    tags: list = []


@app.post("/items/")
async def create_item(item: Item) -> dict:
    return {"name": item.name, "tags": item.tags}


@app.post("/raw/")
async def raw(data: dict):
    return data
