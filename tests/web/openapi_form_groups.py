from typing import Annotated

from fastapi import Depends, FastAPI, Form
from pydantic import AliasChoices, BaseModel, ConfigDict, Field

app = FastAPI()


class Login(BaseModel):
    user: str


class Named(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    age: int
    nick: str = Field(alias="handle")
    name: str = Field(validation_alias=AliasChoices("full", "short"))


class A(BaseModel):
    a: str


class B(BaseModel):
    b: str


def first(data: Annotated[A, Form()]) -> str:
    return data.a


def second(data: Annotated[B, Form()]) -> str:
    return data.b


@app.post("/login")
async def login(data: Annotated[Login, Form()], token: Annotated[str, Form()]) -> str:
    return data.user + token


@app.post("/same")
async def same(login: Annotated[Login, Form()], token: Annotated[str, Form()]) -> str:
    return login.user + token


@app.post("/named")
async def named(data: Annotated[Named, Form()], token: Annotated[str, Form()]) -> str:
    return data.nick + data.name + token


@app.post("/maybe")
async def maybe(token: Annotated[str, Form()], data: Annotated[Named | None, Form()] = None) -> str:
    return token if data is None else data.nick + data.name + token


@app.post("/both")
async def both(x: Annotated[str, Depends(first)], y: Annotated[str, Depends(second)]) -> str:
    return x + y
