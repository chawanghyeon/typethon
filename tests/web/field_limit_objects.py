from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field

STEP = timedelta(minutes=15)
app = FastAPI()


class Slot(BaseModel):
    length: timedelta = Field(gt=timedelta(0), le=timedelta(hours=4))
    pause: timedelta | None = Field(default=None, ge=STEP)
    day: date = Field(ge=date(2025, 1, 1))
    hours: Decimal = Field(multiple_of=Decimal("0.25"), gt=Decimal("0.50"))
    price: Decimal = Field(gt=3, lt=Decimal("1E+2"))


@app.post("/slots")
def add(slot: Slot) -> Slot:
    return slot


@app.get("/find")
def find(
    length: Annotated[timedelta, Query(ge=STEP)],
    price: Annotated[Decimal, Query(gt=Decimal("2.50"))],
    day: Annotated[date, Query(ge=date(2025, 1, 1))],
) -> str:
    return f"{length} {price} {day}"
