from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, computed_field

app = FastAPI()


class Boat(BaseModel):
    name: str
    length: float
    flags: dict[str, bool] = {}


class Skipper(BaseModel):
    id: int
    name: str
    log: list[str] = []
    boats: list[Boat] = []

    @computed_field
    @property
    def fleet(self) -> int:
        return len(self.boats)


def some() -> list[Skipper]:
    return [
        Skipper(id=1, name="Ann", log=["a", "b"], boats=[Boat(name="x", length=2.5), Boat(name="y", length=3)]),
        Skipper(id=2, name="Bo", boats=[Boat(name="z", length=1, flags={"r": True})]),
    ]


HIDDEN = {"log", "id"}


@app.get("/a", response_model_exclude={"__all__": {"log"}}, response_model_exclude_none=True)
def a() -> list[Skipper]:
    return some()


@app.get("/b", response_model_include={"__all__": {"id", "fleet"}})
def b() -> list[Skipper]:
    return some()


@app.get("/c", response_model_exclude={"boats": {0: {"name"}, -1: True}, "log": {0}})
def c() -> Skipper:
    return some()[0]


@app.get("/d", response_model_exclude={"boats": {"__all__": {"length"}}, "id": True})
def d() -> Skipper:
    return some()[1]


@app.get("/e", response_model_include={"ann": {"id", "name"}, "bo": True})
def e() -> dict[str, Skipper]:
    ann, bo = some()
    return {"ann": ann, "bo": bo, "no": Skipper(id=3, name="c")}


@app.get("/f/{n}", response_model_exclude=HIDDEN)
def f(n: int) -> Skipper | None:
    return some()[n] if n < 2 else None


@app.get("/g", response_model_include={1: {"name"}})
def g() -> list[Skipper]:
    return some()


@app.get("/h", response_model_include=["name"])
def h() -> Skipper:
    return some()[0]


@app.get("/i", response_model_exclude={"a": {"b"}})
def i() -> dict[str, Any]:
    return {"a": {"b": 1, "c": 2}, "d": [1]}


@app.get("/j")
def j() -> list[Skipper]:
    return some()
