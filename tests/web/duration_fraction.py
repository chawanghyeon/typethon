from datetime import timedelta

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Wait(BaseModel):
    span: timedelta


@app.post("/wait")
async def wait(body: Wait) -> dict[str, str]:
    return {
        "days": str(body.span.days),
        "seconds": str(body.span.seconds),
        "microseconds": str(body.span.microseconds),
    }


@app.post("/echo")
async def echo(body: Wait) -> Wait:
    return body
