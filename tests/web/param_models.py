from typing import Annotated

from fastapi import Cookie, FastAPI, Form, Header, Query
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI()


class Trace(BaseModel):
    trace_id: str
    span: int = 0


class Visit(BaseModel):
    session_id: str


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = 10
    offset: int = 0


@app.get("/trace")
async def read_trace(trace: Annotated[Trace | None, Header()] = None) -> dict[str, str]:
    if trace is None:
        return {"trace": "none"}
    return {"trace": f"{trace.trace_id} {trace.span}"}


@app.get("/needed")
async def read_needed(trace: Annotated[Trace | None, Header()]) -> dict[str, str]:
    return {"trace": "none" if trace is None else trace.trace_id}


@app.get("/visit")
async def read_visit(visit: Annotated[Visit | None, Cookie()] = None) -> dict[str, str]:
    return {"visit": "none" if visit is None else visit.session_id}


@app.get("/page")
async def read_page(page: Annotated[Page | None, Query()] = None) -> dict[str, int]:
    return {"limit": -1 if page is None else page.limit}


class Login(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    auth_token: str = Field(alias="tok")
    retry_count: int = Field(default=0, alias="tries")


@app.get("/login")
async def read_login(found: Annotated[Login, Header()]) -> dict[str, str]:
    return {"token": found.auth_token, "retries": str(found.retry_count)}


@app.get("/query")
async def read_query(found: Annotated[Login, Query()]) -> dict[str, str]:
    return {"token": found.auth_token, "retries": str(found.retry_count)}


@app.post("/form")
async def read_form(found: Annotated[Login | None, Form()] = None) -> dict[str, str]:
    return {"token": "none" if found is None else found.auth_token}
