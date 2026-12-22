from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

app = FastAPI(strict_content_type=False)
strict = APIRouter(prefix="/strict", strict_content_type=True)


class Item(BaseModel):
    name: str
    price: float


@app.post("/items/")
async def create_item(item: Item) -> Item:
    return item


@strict.post("/items/")
async def create_strict_item(item: Item) -> Item:
    return item


async def create_lenient_item(item: Item) -> Item:
    return item


strict.add_api_route("/lenient/", create_lenient_item, methods=["POST"], strict_content_type=False)


app.include_router(strict)
