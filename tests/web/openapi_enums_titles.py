from enum import StrEnum, auto
from typing import Literal, NamedTuple

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field, RootModel

app = FastAPI()


class Color(StrEnum):
    """The paint of a car."""

    red = "red"
    blue = "blue"


class Size(StrEnum):
    SMALL = auto()
    LARGE = auto()


class Point(NamedTuple):
    x: int
    y: int


class Part(BaseModel):
    """One part of a car."""

    model_config = ConfigDict(title="A part", str_min_length=1, str_max_length=10)

    name: str
    code: str = Field(default="abc", max_length=5)
    weight: float = 0
    sizes: set[int] = {10, 9, 2}


class Car(BaseModel):
    color: Color
    part: Part = Field(title="A part")
    spare: Part = Field(title="Spare")
    counts: dict[Literal["a", "b"], int]
    at: Point
    size: Size = Size.SMALL
    data: bytes = b"abc"


class Tags(RootModel[list[str]]):
    model_config = ConfigDict(json_schema_extra={"examples": [["a", "b"]]})


class Labels(RootModel[list[str]]):
    root: list[str] = Field(title="All labels")


@app.get("/cars")
async def cars(color: Color, size: Size = Size.LARGE) -> str:
    return color.value + size.value


@app.post("/cars")
async def create(car: Car) -> str:
    return car.part.name


@app.post("/tags")
async def tags(tags: Tags) -> int:
    return len(tags.root)


@app.post("/labels")
async def labels(labels: Labels) -> int:
    return len(labels.root)
