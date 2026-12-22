from typing import Annotated, Literal

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field

app = FastAPI()


class FilterParams(BaseModel):
    limit: int = Field(100, gt=0, le=100)
    offset: int = Field(0, ge=0)
    order_by: Literal["created_at", "updated_at"] = "created_at"
    tags: list[str] = []


class StrictFilterParams(BaseModel):
    model_config = {"extra": "forbid"}

    limit: int = Field(100, gt=0, le=100)
    offset: int = Field(0, ge=0)
    order_by: Literal["created_at", "updated_at"] = "created_at"
    tags: list[str] = []


@app.get("/items/")
async def read_items(filter_query: Annotated[FilterParams, Query()]):
    return filter_query


@app.get("/strict/")
async def read_strict(filter_query: Annotated[StrictFilterParams, Query()]) -> StrictFilterParams:
    return filter_query


@app.get("/mixed/{owner}")
async def read_mixed(owner: str, filter_query: Annotated[FilterParams, Query()], q: str | None = None):
    return {"owner": owner, "limit": filter_query.limit, "tags": filter_query.tags, "q": q}
