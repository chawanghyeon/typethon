from typing import Annotated, Any

from fastapi import Body, FastAPI, Query
from pydantic import BaseModel, Field, PositiveInt, field_validator

app = FastAPI()
Tag = Annotated[str, Field(min_length=1, max_length=4)]


class Order(BaseModel):
    name: str
    amounts: list[PositiveInt] = Field(min_length=1)
    prices: dict[str, Annotated[float, Field(gt=0)]] = {}
    tags: set[Tag] = Field(default=set(), max_length=2)
    size: tuple[PositiveInt, PositiveInt] = (1, 1)
    notes: list[Tag | None] | None = None

    @field_validator("amounts", mode="before")
    @classmethod
    def split(cls, value: Any) -> Any:
        return value.split(",") if isinstance(value, str) else value


@app.post("/orders")
async def orders(order: Order) -> Order:
    return order


@app.post("/numbers")
async def numbers(values: list[PositiveInt]) -> int:
    return sum(values)


@app.post("/prices")
async def prices(values: Annotated[dict[Tag, PositiveInt], Body(max_length=2)]) -> dict[str, int]:
    return values


@app.get("/find")
async def find(
    ids: Annotated[list[PositiveInt], Query(max_length=3)], tag: Annotated[list[Tag] | None, Query()] = None
) -> int:
    return len(ids) + len(tag or [])
