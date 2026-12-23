from typing import Annotated

from fastapi import Body, FastAPI
from pydantic import BaseModel

app = FastAPI()


class Cat(BaseModel):
    name: str
    lives: int


class Dog(BaseModel):
    name: str
    tricks: list[str]


@app.post("/describe")
async def describe(pet: Cat | Dog) -> dict[str, str]:
    if isinstance(pet, Cat):
        return {"cat": pet.name, "lives": str(pet.lives)}
    return {"dog": pet.name, "tricks": ",".join(pet.tricks)}


@app.post("/echo")
async def echo(pet: Annotated[Cat | Dog, Body()]) -> Cat | Dog:
    return pet
