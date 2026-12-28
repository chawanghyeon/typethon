from typing import Annotated

from fastapi import Body, FastAPI, Form, Header, Query

app = FastAPI()


@app.get("/query/")
async def query(token: bytes, more: Annotated[list[bytes], Query()]) -> dict[str, int]:
    return {"token": len(token), "more": len(more)}


@app.get("/header/")
async def header(x_token: Annotated[bytes, Header()] = b"none") -> dict[str, int]:
    return {"token": len(x_token)}


@app.post("/body/")
async def body(token: Annotated[bytes, Body()]) -> dict[str, int]:
    return {"token": len(token)}


@app.post("/form/")
async def form(token: Annotated[bytes, Form()]) -> dict[str, int]:
    return {"token": len(token)}
