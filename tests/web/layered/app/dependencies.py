from typing import Annotated

from fastapi import Depends, Header, HTTPException

from app.config import settings
from app.db import items


async def get_token(x_token: Annotated[str, Header()]) -> str:
    if x_token != "secret":
        raise HTTPException(status_code=401, detail="bad token")
    return x_token


async def room_left() -> int:
    left = settings.limit - len(items)
    if left <= 0:
        raise HTTPException(status_code=409, detail="the shop is full")
    return left


Token = Annotated[str, Depends(get_token)]
