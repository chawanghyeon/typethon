from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum, IntEnum
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_serializer, field_validator, model_validator

app = FastAPI()


class Color(str, Enum):  # noqa: UP042
    RED = "red"
    BLUE = "blue"


class Level(IntEnum):
    LOW = 1
    HIGH = 2


class Tag(BaseModel):
    label: str
    weight: int = 1


class TagStored(BaseModel):
    label: str = Field(exclude=True)
    weight: int
    note: str = "n"


class Named(BaseModel):
    first: str
    last: str

    @property
    def full(self) -> str:
        return f"{self.first} {self.last}"

    @property
    def letters(self) -> list[str]:
        return [self.first[0], self.last[0]]

    @property
    def middle(self) -> str | None:
        return None


class Stored(Named):
    model_config = ConfigDict(populate_by_name=True)

    code: str = Field(exclude=True)
    price: float
    rank: int = Field(alias="Rank")
    color: Color
    level: Level
    amount: Decimal
    day: date
    at: datetime
    tag: TagStored
    same: Tag
    tags: list[TagStored]
    by_name: dict[str, TagStored]
    maybe: TagStored | None = None
    either: Tag | None = None
    spare: str = "spare"

    @field_serializer("price")
    def rounded(self, value: float) -> str:
        return f"{value:.1f}"

    @computed_field
    @property
    def size(self) -> int:
        return len(self.tags)


class Shown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first: str
    full: str
    letters: list[str]
    middle: str | None = "unset"
    code: str
    price: float
    rank: float
    color: str
    level: int
    amount: float
    day: datetime
    at: datetime
    tag: Tag
    same: Tag
    tags: list[Tag]
    by_name: dict[str, Tag]
    maybe: Tag | None = None
    either: Tag | None = None
    size: int
    absent: str = "default"

    @field_validator("first")
    @classmethod
    def loud(cls, value: str) -> str:
        return value.upper()


class Aliased(BaseModel):
    given: str = Field(alias="first")
    family: str = Field(validation_alias="last", serialization_alias="surname")


class Either(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    last: str = Field(alias="surname")
    first: str


class Unchanged(BaseModel):
    first: str
    same: Tag

    @model_validator(mode="before")
    @classmethod
    def seen(cls, data: Any) -> Any:
        return data


class Loose(BaseModel):
    model_config = ConfigDict(extra="allow")

    first: str


@dataclass
class Point:
    x: int
    y: int

    @property
    def total(self) -> int:
        return self.x + self.y


class PointOut(BaseModel):
    x: float
    total: int


class Page(BaseModel):
    points: list[PointOut]
    first: PointOut | None = None


@dataclass
class Points:
    points: list[Point]
    first: Point | None = None


def stored() -> Stored:
    return Stored(
        first="Ann",
        last="Lee",
        code="c-1",
        price=2.375,
        rank=3,
        color=Color.BLUE,
        level=Level.HIGH,
        amount=Decimal("1.50"),
        day=date(2024, 5, 1),
        at=datetime(2024, 5, 1, 9, 30),
        tag=TagStored(label="a", weight=2),
        same=Tag(label="b"),
        tags=[TagStored(label="c", weight=3), TagStored(label="d", weight=4)],
        by_name={"e": TagStored(label="e", weight=5)},
        maybe=TagStored(label="f", weight=6),
    )


@app.get("/one", response_model=Shown)
async def one() -> Stored:
    return stored()


@app.get("/many", response_model=list[Shown])
async def many() -> list[Stored]:
    return [stored(), stored()]


@app.get("/keyed", response_model=dict[str, Shown])
async def keyed() -> dict[str, Stored]:
    return {"a": stored()}


@app.get("/optional/{found}", response_model=Shown | None)
async def optional(found: bool) -> Stored | None:
    return stored() if found else None


@app.get("/base", response_model=Named)
async def base() -> Stored:
    return stored()


@app.get("/aliased", response_model=Aliased)
async def aliased() -> Stored:
    return stored()


@app.get("/either", response_model=Either)
async def either() -> Stored:
    return stored()


@app.get("/unchanged", response_model=Unchanged)
async def unchanged() -> Stored:
    return stored()


@app.get("/loose", response_model=Loose)
async def loose() -> Stored:
    return stored()


@app.get("/unset", response_model=Shown, response_model_exclude_unset=True)
async def unset() -> Stored:
    return stored()


@app.get("/less", response_model=Shown, response_model_exclude={"tags", "by_name"})
async def less() -> Stored:
    return stored()


@app.get("/point", response_model=PointOut)
async def point() -> Point:
    return Point(x=1, y=2)


@app.get("/points", response_model=Page)
async def points() -> Points:
    return Points(points=[Point(x=1, y=2), Point(x=3, y=4)], first=Point(x=5, y=6))
