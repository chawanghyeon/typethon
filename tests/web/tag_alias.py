from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI()


class Cat(BaseModel):
    kind: Literal["cat"] = Field(alias="type")
    lives: int


class Dog(BaseModel):
    kind: Literal["dog"] = Field(alias="type")
    tricks: list[str] = []


class Home(BaseModel):
    pet: Cat | Dog = Field(discriminator="kind")


@app.post("/homes")
async def add_home(home: Home) -> Home:
    return home
