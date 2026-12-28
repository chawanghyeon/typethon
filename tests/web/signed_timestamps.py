from datetime import date, datetime

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Event(BaseModel):
    at: datetime


class Day(BaseModel):
    on: date


@app.post("/events")
async def add_event(event: Event) -> Event:
    return event


@app.post("/days")
async def add_day(day: Day) -> Day:
    return day
