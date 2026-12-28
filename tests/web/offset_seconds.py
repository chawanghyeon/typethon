from datetime import datetime, time, timedelta, timezone

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Stamp(BaseModel):
    at: datetime
    clock: time


def stamp(offset: timedelta) -> Stamp:
    zone = timezone(offset)
    return Stamp(at=datetime(1890, 1, 2, 3, 4, 5, tzinfo=zone), clock=time(3, 4, 5, tzinfo=zone))


@app.get("/model")
async def read_model() -> list[Stamp]:
    return [
        stamp(timedelta(hours=5, minutes=30, seconds=15)),
        stamp(timedelta(seconds=-30)),
        stamp(-timedelta(hours=4, minutes=56, seconds=2)),
    ]


@app.get("/bare")
async def read_bare() -> datetime:
    return datetime(1890, 1, 2, 3, 4, 5, tzinfo=timezone(timedelta(minutes=19, seconds=32)))


@app.get("/text")
async def read_text() -> str:
    return datetime(1890, 1, 2, 3, 4, 5, tzinfo=timezone(timedelta(seconds=-30))).isoformat()
