from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException


class Page:
    def __init__(self, skip: int = 0, limit: int = 10) -> None:
        self.skip: int = skip
        self.limit: int = limit


def get_token(x_token: Annotated[str, Header()]) -> str:
    if x_token != "secret":
        raise HTTPException(status_code=401, detail="bad token")
    return x_token


async def get_user(token: Annotated[str, Depends(get_token)]) -> str:
    return "user-" + token


def get_db() -> Iterator[str]:
    try:
        yield "db"
    finally:
        pass


app = FastAPI()
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(get_token)])


@router.get("/me")
async def me(
    user: Annotated[str, Depends(get_user)],
    db: Annotated[str, Depends(get_db)],
    again: Annotated[str, Depends(get_user)],
) -> dict[str, str]:
    return {"user": user, "db": db, "again": again}


app.include_router(router)


@app.get("/list")
async def listing(page: Annotated[Page, Depends()]) -> dict[str, int]:
    return {"skip": page.skip, "limit": page.limit}
