from typing import Annotated

from fastapi import Cookie, FastAPI, Form, Header, Query
from pydantic import AliasChoices, BaseModel, ConfigDict, Field

app = FastAPI()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: str = "nobody"
    age: int = 0


class Loose(BaseModel):
    model_config = ConfigDict(extra="allow")

    user: str = "nobody"


class Filters(BaseModel):
    tags: list[str] = Field(default=[], validation_alias=AliasChoices("tag", "tags"))
    size: int = Field(default=10, validation_alias=AliasChoices("size", "limit"))


class Named(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    kinds: list[str] = Field(default=[], alias="kind")


class Traces(BaseModel):
    x_trace: list[str] = []
    x_depth: int = 0


class Session(BaseModel):
    session: str
    theme: str = "light"


@app.post("/strict")
async def strict(data: Annotated[Strict | None, Form()] = None) -> str:
    return "none" if data is None else f"{data.user} {data.age}"


@app.post("/loose")
async def loose(data: Annotated[Loose | None, Form()] = None) -> Loose | None:
    return data


@app.post("/needed")
async def needed(data: Annotated[Filters | None, Form()]) -> str:
    return "none" if data is None else f"{data.tags} {data.size}"


@app.get("/query")
async def query(given: Annotated[Filters, Query()]) -> str:
    return f"{given.tags} {given.size}"


@app.get("/maybe")
async def maybe(given: Annotated[Filters | None, Query()] = None) -> str:
    return "none" if given is None else f"{given.tags} {given.size}"


@app.get("/only")
async def only(given: Annotated[Strict | None, Query()] = None) -> str:
    return "none" if given is None else f"{given.user} {given.age}"


@app.get("/named")
async def named(given: Annotated[Named, Query()]) -> str:
    return f"{given.kinds}"


@app.get("/traces")
async def traces(given: Annotated[Traces | None, Header()] = None) -> str:
    return "none" if given is None else f"{given.x_trace} {given.x_depth}"


@app.get("/session")
async def session(given: Annotated[Session | None, Cookie()] = None) -> str:
    return "none" if given is None else f"{given.session} {given.theme}"


@app.post("/form")
async def form(given: Annotated[Filters, Form()]) -> str:
    return f"{given.tags} {given.size}"
