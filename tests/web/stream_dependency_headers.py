from collections.abc import AsyncIterable, Iterable
from typing import Annotated

from fastapi import Depends, FastAPI, Response
from fastapi.responses import StreamingResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str


async def marked(response: Response) -> str:
    response.headers["x-mark"] = "dependency"
    response.set_cookie("seen", "yes")
    return "mark"


def accepted(response: Response) -> None:
    response.status_code = 202


@app.get("/items")
async def read_items(mark: Annotated[str, Depends(marked)]) -> AsyncIterable[Item]:
    yield Item(name=mark)
    yield Item(name="two")


@app.get("/events", response_class=EventSourceResponse)
async def read_events(mark: Annotated[str, Depends(marked)]) -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data=mark, id="1")


@app.get("/text", response_class=StreamingResponse, status_code=201, dependencies=[Depends(accepted)])
def read_text(mark: Annotated[str, Depends(marked)]) -> Iterable[str]:
    yield mark


@app.get("/plain")
async def read_plain(mark: Annotated[str, Depends(marked)]) -> Item:
    return Item(name=mark)
