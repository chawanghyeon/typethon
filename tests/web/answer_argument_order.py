from collections.abc import AsyncIterable

from fastapi import FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent

app = FastAPI()
COUNT = 0


def step() -> int:
    global COUNT
    COUNT += 1
    return COUNT


def named(name: str) -> str:
    return f"{name} {step()}"


@app.get("/plain")
async def plain() -> PlainTextResponse:
    return PlainTextResponse(status_code=200 + step(), content=f"text {step()}")


@app.get("/json")
async def as_json() -> JSONResponse:
    return JSONResponse(headers={"x-step": str(step())}, content={"step": step()})


@app.get("/away")
async def away() -> RedirectResponse:
    return RedirectResponse(headers={"x-step": str(step())}, url=f"/plain?n={step()}")


@app.get("/events", response_class=EventSourceResponse)
async def events() -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(id=named("id"), event=named("event"), data=named("data"))
    yield ServerSentEvent(comment=named("comment"), raw_data=named("raw"))
