from typing import Annotated

from fastapi import Depends, FastAPI

app = FastAPI()


def get_query(q: str | None = None) -> str | None:
    return q


@app.get("/items/")
async def read_items(q: Annotated[str, Depends(get_query)]):
    return {"q": q}
