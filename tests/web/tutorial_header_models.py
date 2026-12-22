from typing import Annotated

from fastapi import FastAPI, Header
from pydantic import BaseModel

app = FastAPI()


class CommonHeaders(BaseModel):
    host: str
    save_data: bool
    if_modified_since: str | None = None
    traceparent: str | None = None
    x_tag: list[str] = []


class StrictHeaders(BaseModel):
    model_config = {"extra": "forbid"}

    host: str
    save_data: bool
    if_modified_since: str | None = None
    traceparent: str | None = None
    x_tag: list[str] = []


class LenientHeaders(BaseModel):
    host: str
    user_agent: str | None = None


@app.get("/items/")
async def read_items(headers: Annotated[CommonHeaders, Header()]):
    return headers


@app.get("/strict/")
async def read_strict(headers: Annotated[StrictHeaders, Header()]):
    return headers


@app.get("/lenient/")
async def read_lenient(headers: Annotated[LenientHeaders, Header()]):
    return {"host": headers.host, "user_agent": headers.user_agent}


@app.get("/old/")
async def read_old(headers: LenientHeaders = Header()):
    return {"host": headers.host}
