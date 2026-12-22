from typing import Annotated

from fastapi import Depends, FastAPI
from pydantic import BaseModel


class Payload(BaseModel):
    name: str


def current() -> str:
    return "real"


def fake(payload: Payload) -> str:
    return payload.name


app = FastAPI()
app.dependency_overrides[current] = fake


@app.get("/")
async def read(user: Annotated[str, Depends(current)]) -> dict[str, str]:
    return {"user": user}
