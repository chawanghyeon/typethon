from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI()


class Reply(BaseModel):
    text: str
    below: "list[Reply]" = []


class Left(BaseModel):
    right: "Right | None" = None


class Right(BaseModel):
    left: Left | None = None
    n: int = 0


class Tag(BaseModel):
    name: str


class Owner(BaseModel):
    tags: list[Tag] = []


class Holder(BaseModel):
    reply: Reply | None = None
    owner: Owner


class Mark(BaseModel):
    price: float = Field(default=0.0, alias="cost")
    tag: Tag | None = None


@app.post("/r")
def make(r: Reply) -> Reply:
    return r


@app.post("/l")
def left(r: Left) -> Right:
    return Right(left=r)


@app.post("/h")
def hold(r: Holder) -> Holder:
    return r


@app.post("/m")
def mark(r: Mark) -> Mark:
    return r


@app.post("/o")
def own_it(r: Owner) -> list[Owner]:
    return [r]
