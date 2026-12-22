from typing import Annotated

from fastapi import FastAPI, Form
from pydantic import BaseModel

app = FastAPI()


class FormData(BaseModel):
    username: str
    password: str


class StrictFormData(BaseModel):
    model_config = {"extra": "forbid"}

    username: str
    password: str


@app.post("/login/")
async def login(data: Annotated[FormData, Form()]):
    return data


@app.post("/strict-login/")
async def strict_login(data: Annotated[StrictFormData, Form()]):
    return data


@app.post("/old-login/")
async def old_login(data: FormData = Form()):
    return {"username": data.username}
