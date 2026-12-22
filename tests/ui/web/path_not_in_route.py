from typing import Annotated

from fastapi import FastAPI, Path

app = FastAPI()


@app.get("/items")
async def read(item_id: Annotated[int, Path()]) -> dict[str, int]:
    return {"id": item_id}
