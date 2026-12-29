from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    id: int
    title: str
    note: str | None = None


@app.get("/items", response_model_include={"id", "title"})
async def items() -> list[Item]:
    return [Item(id=1, title="a"), Item(id=2, title="b", note="c")]


@app.get("/first", response_model_exclude={"note"})
async def first() -> Item:
    return Item(id=1, title="a")
