from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app import db
from app.dependencies import Token, room_left
from app.models import Item, Stored

router = APIRouter(prefix="/items", tags=["items"])


@router.post("/", status_code=201)
async def create_item(item: Item, token: Token, left: Annotated[int, Depends(room_left)]) -> Stored:
    return db.add(item)


@router.get("/{item_id}")
async def read_item(item_id: int) -> Stored:
    stored = db.find(item_id)
    if stored is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return stored


@router.get("/")
async def read_items() -> list[Stored]:
    return list(db.items.values())
