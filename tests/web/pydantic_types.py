from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field, NonNegativeInt, PositiveInt, RootModel, SecretStr, conint, constr

app = FastAPI()


class Cat(BaseModel):
    kind: Literal["cat"] = "cat"
    lives: PositiveInt = 9


class Dog(BaseModel):
    kind: Literal["dog"] = "dog"
    bark: str


class Signup(BaseModel):
    user: constr(min_length=3, max_length=10)
    password: SecretStr
    age: conint(ge=18, le=120)
    pet: Cat | Dog = Field(discriminator="kind")


class Tags(RootModel[list[str]]):
    pass


@app.post("/signup")
async def signup(body: Signup) -> Signup:
    return body


@app.post("/tags")
async def tags(names: Tags) -> Tags:
    return names


@app.get("/limit")
async def limit(n: PositiveInt = 1, skip: NonNegativeInt = 0) -> dict[str, int]:
    return {"n": n, "skip": skip}
