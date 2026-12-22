from enum import IntEnum, StrEnum
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Color(StrEnum):
    red = "red"
    green = "green"
    blue = "blue"


class Level(IntEnum):
    low = 1
    high = 2


class Pet(BaseModel):
    name: str
    nickname: str | None = None
    color: Color = Color.red
    level: Level = Level.low
    age: int | None = None
    weight: float | None = None
    tags: list[str] | None = None
    mode: Literal["wild", "tame"] = "tame"


@app.post("/pets/")
async def create_pet(pet: Pet) -> Pet:
    return pet


@app.get("/colors/{color}")
async def read_color(color: Color) -> dict[str, str]:
    return {"color": color.value, "name": color.name}


@app.get("/levels")
async def read_level(level: Level = Level.high) -> dict[str, int]:
    return {"level": level.value}


@app.get("/kinds")
async def read_kind(kind: Literal["cat", "dog"] = "cat", color: Color | None = None) -> dict[str, str]:
    return {"kind": kind, "color": color.value if color else "none"}


@app.get("/nullable")
async def nullable(a: int | None = None, b: Level | None = None) -> dict[str, str]:
    return {"a": "none" if a is None else str(a), "b": "none" if b is None else str(b.value)}
