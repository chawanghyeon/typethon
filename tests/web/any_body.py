from typing import Any

from fastapi import FastAPI, Request

from typethon import inout

app = FastAPI()


def leaves(value: Any, prefix: str, out: inout[dict[str, str]]) -> None:  # noqa: ANN401
    if isinstance(value, dict):
        for key, child in value.items():
            leaves(child, f"{prefix}/{key}", out)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            leaves(child, f"{prefix}/{i}", out)
    else:
        out[prefix] = type(value).__name__


@app.post("/leaves")
async def read_leaves(request: Request) -> dict[str, str]:
    data: Any = await request.json()
    out: dict[str, str] = {}
    leaves(data, "", out)
    return out


@app.post("/count")
async def read_count(request: Request) -> dict[str, int]:
    data: Any = await request.json()
    if isinstance(data, list):
        return {"items": len(data)}
    if isinstance(data, dict):
        return {"keys": len(data)}
    return {"scalar": 1}
