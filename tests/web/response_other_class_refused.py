from datetime import date, datetime
from decimal import Decimal

from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator

app = FastAPI()


class Inner(BaseModel):
    day: date


class Stored(BaseModel):
    name: str = Field(alias="title")
    count: int
    day: date
    at: datetime
    amount: Decimal
    inner: Inner

    @property
    def broken(self) -> int:
        return 1 // (self.count - self.count)


class Name(BaseModel):
    title: str


class Count(BaseModel):
    count: str


class Day(BaseModel):
    day: str


class Moment(BaseModel):
    at: date


class Amount(BaseModel):
    amount: str


class Long(BaseModel):
    name: str = Field(min_length=10)


class Checked(BaseModel):
    count: int

    @field_validator("count")
    @classmethod
    def many(cls, value: int) -> int:
        if value < 100:
            raise ValueError("too few")
        return value


class InnerText(BaseModel):
    day: str


class Nested(BaseModel):
    inner: InnerText


class Broken(BaseModel):
    broken: int


class Fits(BaseModel):
    name: str
    count: int


def stored() -> Stored:
    return Stored(
        title="fair",
        count=3,
        day=date(2024, 5, 1),
        at=datetime(2024, 5, 1, 9, 30),
        amount=Decimal("1.50"),
        inner=Inner(day=date(2024, 5, 2)),
    )


@app.get("/fits", response_model=Fits)
async def read_fits() -> Stored:
    return stored()


@app.get("/name", response_model=Name)
async def read_name() -> Stored:
    return stored()


@app.get("/count", response_model=Count)
async def read_count() -> Stored:
    return stored()


@app.get("/day", response_model=Day)
async def read_day() -> Stored:
    return stored()


@app.get("/moment", response_model=Moment)
async def read_moment() -> Stored:
    return stored()


@app.get("/amount", response_model=Amount)
async def read_amount() -> Stored:
    return stored()


@app.get("/long", response_model=Long)
async def read_long() -> Stored:
    return stored()


@app.get("/checked", response_model=Checked)
async def read_checked() -> Stored:
    return stored()


@app.get("/nested", response_model=Nested)
async def read_nested() -> Stored:
    return stored()


@app.get("/broken", response_model=Broken)
async def read_broken() -> Stored:
    return stored()
