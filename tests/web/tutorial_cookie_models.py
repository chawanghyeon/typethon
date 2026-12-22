from typing import Annotated

from fastapi import Cookie, FastAPI
from pydantic import BaseModel

app = FastAPI()


class Cookies(BaseModel):
    session_id: str
    fatebook_tracker: str | None = None
    googall_tracker: str | None = None


class StrictCookies(BaseModel):
    model_config = {"extra": "forbid"}

    session_id: str
    fatebook_tracker: str | None = None
    googall_tracker: str | None = None


@app.get("/items/")
async def read_items(cookies: Annotated[Cookies, Cookie()]):
    return cookies


@app.get("/strict/")
async def read_strict(cookies: Annotated[StrictCookies, Cookie()]):
    return cookies


@app.get("/old/")
async def read_old(cookies: Cookies = Cookie()):
    return {"session_id": cookies.session_id}
