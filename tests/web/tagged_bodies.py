from typing import Annotated, Literal

from fastapi import Body, FastAPI
from pydantic import BaseModel, Field


class Opened(BaseModel):
    kind: Literal["opened"]
    by: str


class Closed(BaseModel):
    kind: Literal["closed", "merged"]
    after: int = Field(ge=0)


Event = Annotated[Opened | Closed, Field(discriminator="kind")]


class Batch(BaseModel):
    events: list[Event]
    named: dict[str, Event] = {}


app = FastAPI()


@app.post("/one")
def one(event: Event) -> Event:
    return event


@app.post("/body")
def body(event: Annotated[Opened | Closed, Body(discriminator="kind")]) -> str:
    return event.kind


@app.post("/many")
def many(events: list[Event]) -> list[Event]:
    return events


@app.post("/batch")
def batch(found: Batch) -> Batch:
    return found
