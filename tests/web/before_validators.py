from typing import Annotated, Any, Literal

from fastapi import FastAPI, Query
from pydantic import BaseModel, BeforeValidator, Field, ValidationInfo, field_validator, model_validator

app = FastAPI()

Kind = Literal["pulse", "sleep"]
Order = Literal["asc", "desc"]


def words(value: Any) -> Any:
    if isinstance(value, str):
        return value.split(" ")
    if isinstance(value, dict):
        raise ValueError("a text or a list of words")
    return [value] if isinstance(value, int) else None


class Amount(BaseModel):
    cents: int = Field(ge=1)
    note: str | None = None

    @field_validator("cents", mode="before")
    @classmethod
    def whole(cls, value: Any) -> Any:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("an amount is a whole number of cents")
        return value


class Card(BaseModel):
    code: str
    low: float | None = None
    high: float | None = None
    tags: Annotated[list[str], BeforeValidator(words)] = []
    amounts: list[Amount] = []

    @field_validator("low", "high", mode="before")
    @classmethod
    def limit(cls, value: Any, info: ValidationInfo) -> Any:
        if value is not None and isinstance(value, (bool, str)):
            raise ValueError(f"{info.field_name} must be a number or null")
        assert value != 13, "unlucky"
        return value


class Named(BaseModel):
    first: str
    last: str = "-"

    @model_validator(mode="before")
    @classmethod
    def from_text(cls, data: Any) -> Any:
        if isinstance(data, str):
            return {"first": data}
        if isinstance(data, dict) and "nobody" in data:
            raise ValueError("nobody is not a name")
        return data


class People(BaseModel):
    people: list[Named]


@app.post("/cards")
def add_card(card: Card) -> Card:
    return card


@app.post("/amounts")
def add_amounts(amounts: list[Amount]) -> int:
    return sum(amount.cents for amount in amounts)


@app.post("/names")
def add_name(name: Named) -> Named:
    return name


@app.post("/people")
def add_people(people: People) -> People:
    return people


@app.get("/entries/{kind}")
def entries(kind: Kind, order: Order = "asc", also: Annotated[list[Kind] | None, Query()] = None) -> dict[str, str]:
    return {"kind": kind, "order": order, "also": ",".join(also or [])}
