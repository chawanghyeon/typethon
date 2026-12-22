from typing import Annotated, Union

from fastapi import Cookie, FastAPI

app = FastAPI()


@app.get("/items/")
async def read_items(ads_id: Annotated[str | None, Cookie()] = None):
    return {"ads_id": ads_id}


@app.get("/old-items/")
async def read_old_items(ads_id: Union[str, None] = Cookie(default=None)):
    return {"ads_id": ads_id}


@app.get("/required/")
async def read_required(session_id: Annotated[str, Cookie()], count: Annotated[int, Cookie()] = 0):
    return {"session_id": session_id, "count": count}


@app.get("/validated/")
async def read_validated(token: Annotated[str, Cookie(min_length=3, max_length=8, description="A token")]):
    return {"token": token}


@app.get("/lists/")
async def read_lists(ids: Annotated[list[int], Cookie()] = [1]):
    return {"ids": ids}
