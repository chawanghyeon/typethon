from typing import Any

import orjson
from fastapi import FastAPI, Response
from fastapi.responses import ORJSONResponse
from pydantic import BaseModel

app = FastAPI()


class CustomORJSONResponse(Response):
    media_type = "application/json"

    def render(self, content: Any) -> bytes:  # noqa: ANN401
        assert orjson is not None, "orjson must be installed"
        return orjson.dumps(content, option=orjson.OPT_INDENT_2)


class CompactResponse(Response):
    media_type = "application/json"

    def render(self, content: Any) -> bytes:  # noqa: ANN401
        return orjson.dumps(content)


class SortedResponse(Response):
    media_type = "application/json"

    def render(self, content: Any) -> bytes:  # noqa: ANN401
        return orjson.dumps(content, option=orjson.OPT_SORT_KEYS | orjson.OPT_APPEND_NEWLINE)


class Inner(BaseModel):
    z: int
    y: list[dict[str, int]]


class Outer(BaseModel):
    b: int
    a: Inner
    c: str


@app.get("/", response_class=CustomORJSONResponse)
async def main():
    return {"message": "Hello World"}


@app.get("/indent/", response_class=CustomORJSONResponse)
async def read_indent() -> dict[str, list[list[int]]]:
    return {"grid": [[1, 2], []], "none": []}


@app.get("/floats/", response_class=CompactResponse)
async def read_floats() -> dict[str, float]:
    return {
        "tenth": 0.1,
        "big": 1e16,
        "half": 1.5,
        "zero": -0.0,
        "whole": 100.0,
        "small": 1e-5,
        "tiny": 1e-7,
        "huge": 1.5e300,
    }


@app.get("/strings/", response_class=CompactResponse)
async def read_strings() -> dict[str, str]:
    return {"slash": "a/b", "korean": "한글 é €", "text": 'tab\there\nnew "quoted" \\ back \x01 end'}


@app.get("/sorted/", response_class=SortedResponse)
async def read_sorted() -> Outer:
    return Outer(b=1, a=Inner(z=2, y=[{"d": 1, "c": 2}]), c="x")


@app.get("/library/", response_class=ORJSONResponse)
async def read_library() -> list[list[float]]:
    return [[0.1, 1e16], [], [1.5, -0.0]]


@app.get("/library-strings/", response_class=ORJSONResponse)
async def read_library_strings() -> dict[str, str]:
    return {"slash": "a/b", "korean": "한글 é €"}
