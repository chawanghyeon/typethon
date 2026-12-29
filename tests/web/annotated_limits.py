from decimal import Decimal
from typing import Annotated, Literal

import uvicorn
from fastapi import Body, FastAPI, Path, Query
from pydantic import AfterValidator, BaseModel, Field

Money = Annotated[Decimal, Field(ge=0, decimal_places=2)]
Count = Annotated[int, Field(gt=0)]
Tag = Annotated[str, Field(min_length=2, max_length=4)]
Lower = Annotated[str, AfterValidator(str.lower)]
Number = Annotated[int, Path(ge=1)]


class Cat(BaseModel):
    kind: Literal["cat"]
    lives: Count


class Dog(BaseModel):
    kind: Literal["dog"]
    name: Tag | None = None


Pet = Annotated[Cat | Dog, Field(discriminator="kind")]


class Bid(BaseModel):
    price: Money
    many: Count = 1
    pet: Pet | None = None
    owner: Lower = "none"


app = FastAPI()


@app.post("/bids/{number}")
def bid(number: Number, bid: Bid) -> Bid:
    return bid


@app.get("/count")
def count(n: Count, tag: Tag | None = None) -> str:
    return f"{n} {tag}"


@app.get("/spread")
def spread(n: Annotated[int, Field(gt=0)] | None = None, m: Annotated[Count, Query(lt=9)] = 3) -> str:
    return f"{n} {m}"


@app.post("/one")
def one(tag: Annotated[Tag, Body()]) -> str:
    return tag


if __name__ == "__main__":
    uvicorn.run(app)
