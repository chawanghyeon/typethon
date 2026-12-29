from typing import Annotated

from fastapi import Body, FastAPI, Form, Header
from pydantic import BaseModel, SecretStr

app = FastAPI()


class Login(BaseModel):
    name: str
    password: SecretStr


@app.post("/login")
def login(body: Login) -> dict[str, int]:
    return {"n": len(body.password.get_secret_value())}


@app.post("/one")
def one(password: Annotated[SecretStr, Body(embed=True)]) -> dict[str, str]:
    return {"p": password.get_secret_value(), "shown": str(password)}


@app.post("/two")
def two(user: Annotated[str, Body()], password: Annotated[SecretStr, Body(min_length=3)]) -> dict[str, str]:
    return {"p": password.get_secret_value(), "user": user}


@app.post("/form")
def form(password: Annotated[SecretStr, Form()]) -> dict[str, str]:
    return {"p": password.get_secret_value()}


@app.get("/head")
def head(x_key: Annotated[SecretStr, Header()]) -> dict[str, str]:
    return {"p": x_key.get_secret_value()}
