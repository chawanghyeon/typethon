from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import FastAPI, Header
from pydantic import BaseModel, Field

app = FastAPI()


class Stamp(BaseModel):
    at: datetime
    day: date
    clock: time
    span: timedelta


class Event(BaseModel):
    name: str
    starts: datetime
    day: date | None = None
    length: timedelta = timedelta(hours=1)
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))  # noqa: UP017


@app.get("/days/{day}")
async def read_day(day: date) -> dict[str, str]:
    return {"day": day.isoformat(), "weekday": day.strftime("%A")}


@app.get("/stamp")
async def stamp(at: datetime, day: date, clock: time, span: timedelta = timedelta(minutes=90)) -> Stamp:
    return Stamp(at=at, day=day, clock=clock, span=span)


@app.get("/since")
async def since(x_since: Annotated[datetime | None, Header()] = None) -> dict[str, str]:
    return {"since": "none" if x_since is None else x_since.isoformat()}


@app.post("/events")
async def add_event(event: Event) -> dict[str, str]:
    ends = event.starts + event.length
    return {
        "name": event.name,
        "ends": ends.isoformat(),
        "utc": str(event.created.isoformat().endswith("+00:00")),
        "day": "none" if event.day is None else event.day.isoformat(),
    }


@app.post("/echo")
async def echo(event: Event) -> Stamp:
    return Stamp(at=event.starts, day=event.starts.date(), clock=event.starts.time(), span=event.length)
