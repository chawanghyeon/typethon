from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Header, Query
from pydantic import BaseModel, Field

app = FastAPI()


class Entry(BaseModel):
    id: UUID
    price: Decimal = Field(max_digits=6, decimal_places=2, gt=0)
    tags: list[UUID] = []
    note: Decimal | None = None


@app.get("/price/{amount}")
async def price(amount: Decimal) -> dict[str, str]:
    return {"amount": str(amount), "double": str(amount * 2)}


@app.get("/search")
async def search(low: Annotated[Decimal, Query(ge=0, le=100)], owner: UUID | None = None) -> dict[str, str]:
    return {"low": str(low), "owner": str(owner) if owner is not None else "none"}


@app.get("/whoami")
async def whoami(x_token: Annotated[UUID, Header()]) -> dict[str, str]:
    return {"token": x_token.hex}


@app.post("/entries")
async def create(entry: Entry) -> Entry:
    return entry
