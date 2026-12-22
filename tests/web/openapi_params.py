from enum import IntEnum
from typing import Annotated

from fastapi import Body, Cookie, FastAPI, Header, Path, Query
from pydantic import BaseModel, Field

app = FastAPI(title="Params", description="Every parameter", openapi_url="/api/openapi.json", docs_url="/api/docs")


class Rank(IntEnum):
    low = 1
    high = 2


class Point(BaseModel):
    """A point."""

    x: int = Field(ge=0, lt=10, multiple_of=2)
    y: float = Field(default=1.5, gt=0, le=9.5, title="Why", description="up", examples=[1.5, 2.5])
    rank: Rank = Rank.low
    names: dict[str, list[int]] = {}
    pair: tuple[int, str] = (1, "a")
    seen: set[int] = Field(default=set(), max_length=4)


@app.get("/n/{n}")
async def numbers(
    n: Annotated[int, Path(ge=1, le=100, multiple_of=5, description="a number", examples=[5, 10])],
    f: Annotated[float, Query(gt=0, lt=1, title="Fraction", deprecated=True)] = 0.5,
    s: Annotated[str | None, Query(min_length=2, max_length=5, pattern="^a", description="text")] = None,
    tags: Annotated[list[str] | None, Query(alias="t", max_length=3)] = None,
    many: Annotated[list[int], Query(min_length=1)] = [1, 2],
    rank: Rank = Rank.high,
    maybe: Annotated[Rank | None, Query(description="maybe a rank")] = None,
) -> dict[str, float]:
    return {"n": float(n), "f": f, "many": float(len(many)), "rank": float(rank.value)}


@app.get("/h")
async def headers(
    x_one: Annotated[str, Header(description="first", max_length=9)],
    x_two: Annotated[list[int] | None, Header()] = None,
    theme: Annotated[str, Cookie(title="Theme", examples=["dark"])] = "light",
) -> list[str]:
    return [x_one, theme]


@app.post("/p", description="Takes a point", response_description="The point")
async def points(point: Point) -> Point:
    return point


@app.put("/p/{key}", responses={404: {"description": "No point"}, 409: {"model": Point}})
async def replace(
    key: str, point: Point, note: Annotated[str, Body(max_length=20, description="why")] = "none"
) -> dict[str, Point]:
    return {key: point}


@app.post("/list")
async def listed(points: list[Point]) -> tuple[int, float]:
    return len(points), sum((p.y for p in points), 0.0)
