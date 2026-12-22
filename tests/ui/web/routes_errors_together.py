from typing import Annotated

from fastapi import FastAPI, Path

app = FastAPI()


@app.get("items")
async def no_slash() -> dict[str, int]:
    return {"id": 1}


@app.get("/items")
async def read(item_id: Annotated[int, Path()]) -> dict[str, int]:
    return {"id": item_id}


@app.get("/sum")
async def total() -> dict[str, int]:
    return {"n": "a" + 1}
