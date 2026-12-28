from typing import Annotated

from fastapi import FastAPI, Form, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI()


class Step(BaseModel):
    size: int


class Login(BaseModel):
    name: str
    age: int


@app.exception_handler(RequestValidationError)
async def refused(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content=jsonable_encoder({"count": len(exc.errors()), "body": exc.body}))


@app.post("/orders")
async def order(name: Annotated[str, Form(min_length=2)], amount: Annotated[int, Form()]) -> dict[str, int]:
    return {name: amount}


@app.post("/login")
async def login(given: Annotated[Login, Form()]) -> str:
    return given.name


@app.post("/start/{number}")
async def start(number: int, dry: bool = False) -> dict[str, int | bool]:
    return {"number": number, "dry": dry}


@app.post("/step/{number}")
async def step(number: int, step: Step) -> dict[str, int]:
    return {"number": number + step.size}
