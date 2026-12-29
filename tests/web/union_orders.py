from datetime import date
from typing import Annotated

from fastapi import Body, FastAPI
from pydantic import BaseModel, Field

app = FastAPI()
Cell = str | bool | None


class Small(BaseModel):
    z: int


class Big(BaseModel):
    a: str


class Sheet(BaseModel):
    cells: dict[str, str | bool | None] = {}
    rows: list[list[str | int]] = []
    pairs: tuple[str | bool, int | None] = ("a", None)
    named: list[Cell] = Field(default=[], max_length=3)
    models: list[Small | Big] = []


@app.get("/a")
def a() -> dict[str, bool | str | None]:
    return {"x": True}


@app.get("/b")
def b() -> dict[str, str | bool | None]:
    return {"x": True}


@app.get("/c")
def c() -> list[str | int]:
    return [1, "a"]


@app.get("/d", response_model=dict[str, list[str | bool]])
def d() -> dict[str, list[str | bool]]:
    return {"x": [True, "b"]}


@app.post("/e")
def e(sheet: Sheet) -> Sheet:
    return sheet


@app.post("/f")
def f(items: list[str | int | date]) -> dict[str, Cell]:
    return {"n": str(len(items)), "first": repr(items[0])}


@app.post("/g")
def g(items: Annotated[dict[str, str | float], Body()], q: str | int = "x") -> list[Cell]:
    return [repr(items), repr(q)]


@app.get("/h")
def h() -> list[Small | Big]:
    return [Big(a="x"), Small(z=1)]
