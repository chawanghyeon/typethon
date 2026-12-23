from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field, field_serializer

app = FastAPI()
callbacks = APIRouter()
key = APIKeyHeader(name="x-key")


class Audit(BaseModel):
    by: str


class Price(BaseModel):
    amount: int


class Item(BaseModel):
    name: str
    audit: Audit = Field(exclude=True)
    price: Price

    @field_serializer("price")
    def shown(self, value: Price) -> str:
        return str(value.amount)


class Event(BaseModel):
    name: str


@callbacks.post("{$callback_url}/events")
def on_event(body: Event, token: Annotated[str, Depends(key)]) -> None:
    pass


@app.get("/start", callbacks=callbacks.routes)
async def start() -> str:
    return "ok"


@app.get("/item")
async def item() -> Item:
    return Item(name="a", audit=Audit(by="b"), price=Price(amount=3))
