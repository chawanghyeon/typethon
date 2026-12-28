from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Step(BaseModel):
    size: Literal[1, 2, "auto"]


@app.get("/mixed")
async def mixed(n: Literal[1, "1", "two"] = "two") -> str:
    return repr(n)


@app.post("/step")
async def step(given: Step) -> str:
    return repr(given.size)
