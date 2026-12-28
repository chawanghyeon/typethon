from enum import IntEnum

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Base(BaseModel):
    name: str
    price: float | None = None
    note: str | None = None


class Part(BaseModel):
    size: int = 0


class Bolt(Part):
    thread: str = "m3"


class Whole(BaseModel):
    part: Part | None = None
    code: int | str = 0


class Made(Whole):
    part: Bolt = Bolt()
    code: str = "x"


class Priced(Base):
    price: float = 1.0
    stock: int = 0


@app.get("/one", response_model=Base, response_model_exclude_unset=True)
async def one() -> Priced:
    return Priced(name="nail")


@app.get("/many", response_model=list[Base], response_model_exclude_unset=True)
async def many() -> list[Priced]:
    return [Priced(name="nail", price=2.5), Priced(name="screw", stock=3)]


@app.post("/echo", response_model=Base, response_model_exclude_unset=True)
async def echo(item: Priced) -> Priced:
    return item


@app.get("/whole", response_model=Whole, response_model_exclude_unset=True)
async def whole(given: bool) -> Made:
    return Made(part=Bolt(size=3), code="b7") if given else Made()


class Level(IntEnum):
    LOW = 10
    HIGH = 20


class Rated(BaseModel):
    level: int | None = None
    part: Part | None = None


class Leveled(Rated):
    level: Level = Level.LOW
    part: Bolt | None = None


@app.get("/rated", response_model=Rated, response_model_exclude_unset=True)
async def rated(size: int | None = None) -> Leveled:
    return Leveled(level=Level.HIGH) if size is None else Leveled(level=Level.LOW, part=Bolt(size=size))
