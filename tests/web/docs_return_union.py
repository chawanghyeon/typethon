from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()

users = {"alice": "secret", "bob": "hunter2"}


class Account(BaseModel):
    name: str
    password: str


def authenticate(name: str, password: str) -> Account | Literal[False]:
    if name not in users:
        return False
    account = Account(name=name, password=users[name])
    if account.password != password:
        return False
    return account


def find(name: str) -> Account | None:
    if name in users:
        return Account(name=name, password=users[name])
    return None


@app.get("/login/{name}")
async def login(name: str, password: str):
    user = authenticate(name, password)
    if not user:
        raise HTTPException(status_code=401, detail="bad login")
    return {"name": user.name}


@app.get("/users/{name}")
async def read_user(name: str):
    found = find(name)
    if found is None:
        raise HTTPException(status_code=404, detail="no such user")
    return {"name": found.name}
