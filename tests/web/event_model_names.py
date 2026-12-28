from collections.abc import AsyncIterable

from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI()


class Item(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(alias="itemName")
    price: float
    note: str | None = Field(default=None, serialization_alias="remark")


@app.get("/items", response_class=EventSourceResponse)
async def items() -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data=Item(name="café", price=2.5), id="1")
    yield ServerSentEvent(data=[Item(name="café", price=2.5, note="hot")], id="2")


@app.get("/item")
async def item() -> Item:
    return Item(name="café", price=2.5)
