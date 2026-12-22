import json
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, field_validator

app = FastAPI()


class M(BaseModel):
    n: int

    @field_validator("n")
    @classmethod
    def positive(cls, v: int) -> int:
        if v < 0:
            raise ValueError("negative")
        return v


def value() -> int:
    return 1


def name() -> int:
    return 2


def text() -> int:
    return 3


def i() -> int:
    return 4


def key() -> int:
    return 5


def lines() -> int:
    return 6


def parts() -> int:
    return 7


def out() -> int:
    return 8


def error() -> int:
    return 9


def count() -> int:
    return 10


@app.post("/m")
async def path(m: M, request: Request) -> dict[str, Any]:
    if m.n == 5:
        raise HTTPException(404, {"a": 1})
    total = value() + name() + text() + i() + key() + lines() + parts() + out() + error() + count()
    return {"m": m, "t": total, "h": request.headers.get("x-a", "none"), "j": json.loads("[1]")}
