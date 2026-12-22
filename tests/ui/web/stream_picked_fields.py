from collections.abc import AsyncIterable

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    price: float


@app.get("/items", response_model_include={"name"})
async def items() -> AsyncIterable[Item]:
    yield Item(name="a", price=1.0)
