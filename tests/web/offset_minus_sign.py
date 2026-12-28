from datetime import datetime, time

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Event(BaseModel):
    at: datetime
    clock: time | None = None


@app.post("/events")
async def add_event(event: Event) -> Event:
    return event


@app.get("/since")
async def since(at: datetime) -> dict[str, datetime]:
    return {"at": at}
