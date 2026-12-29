from typing import Annotated

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field, FiniteFloat

app = FastAPI()


class Reading(BaseModel):
    level: float = Field(gt=0, allow_inf_nan=False)
    drift: FiniteFloat | None = None


@app.post("/readings")
def add(reading: Reading) -> Reading:
    return reading


@app.get("/scaled")
def scaled(
    by: Annotated[float, Query(allow_inf_nan=False, le=10)],
    times: Annotated[int, Query(allow_inf_nan=False)] = 1,
    shift: FiniteFloat = 0.0,
) -> dict[str, float]:
    return {"value": by * times + shift}
