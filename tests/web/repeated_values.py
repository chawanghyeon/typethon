from typing import Annotated

from fastapi import FastAPI, Form, Header, Query
from pydantic import BaseModel

app = FastAPI()


class Area(BaseModel):
    corner: tuple[int, int] = (0, 0)
    marks: list[int] | str = "none"


@app.get("/point")
async def point(p: Annotated[tuple[int, int], Query()]) -> list[int]:
    return [p[0], p[1]]


@app.get("/pair")
async def pair(p: Annotated[tuple[str, float] | None, Query()] = None) -> dict[str, float]:
    if p is None:
        return {"none": 0.0}
    return {p[0]: p[1]}


@app.get("/marks")
async def marks(x_mark: Annotated[tuple[str, str], Header()] = ("a", "b")) -> list[str]:
    return [x_mark[1], x_mark[0]]


@app.get("/ids")
async def ids(q: Annotated[list[int] | int, Query()] = 0) -> str:
    if isinstance(q, int):
        return f"one {q}"
    return f"many {q}"


@app.get("/words")
async def words(q: Annotated[list[int] | str, Query()]) -> str:
    if isinstance(q, str):
        return f"text {q}"
    return f"many {q}"


@app.get("/area")
async def area(given: Annotated[Area, Query()]) -> Area:
    return given


@app.post("/corner")
async def corner(p: Annotated[tuple[int, int], Form()]) -> int:
    return p[0] * p[1]
