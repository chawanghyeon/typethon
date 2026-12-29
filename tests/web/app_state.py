from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from typethon import inout


class Settings:
    def __init__(self, name: str, limit: int) -> None:
        self.name: str = name
        self.limit: int = limit


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.started: bool = True
    app.state.queue: list[str] = ["first"]
    app.state.log = ["started"]
    app.state.counts = {"asked": 0}
    yield


app = FastAPI(lifespan=lifespan)
app.state.settings = Settings("typethon", 3)
app.state.tags: list[str] = ["a", "b"]
app.state.hits: int = 0


@app.get("/settings")
async def read_settings(request: Request) -> dict[str, str]:
    return {"name": request.app.state.settings.name, "limit": str(request.app.state.settings.limit)}


@app.post("/hit")
async def hit(request: Request) -> dict[str, int]:
    request.app.state.hits += 1
    return {"hits": request.app.state.hits}


@app.post("/tags/{tag}")
async def add_tag(tag: str, request: Request) -> list[str]:
    request.app.state.tags.append(tag)
    return request.app.state.tags


@app.get("/started")
async def started(request: Request) -> dict[str, bool]:
    return {"started": request.app.state.started}


@app.post("/queue/{item}")
async def push(item: str, request: Request) -> list[str]:
    request.app.state.queue.append(item)
    return request.app.state.queue


@app.post("/late/{value}")
async def set_late(value: str, request: Request) -> dict[str, str]:
    request.app.state.late: str = value
    return {"late": request.app.state.late}


@app.get("/late")
async def get_late(request: Request) -> dict[str, str]:
    return {"late": request.app.state.late}


@app.get("/asked")
async def asked(request: inout[Request]) -> dict[str, str]:
    request.state.who = request.headers.get("x-who") or f"guest {len(request.app.state.log)}"
    request.app.state.log.append(request.state.who)
    request.app.state.counts["asked"] += 1
    return {
        "who": request.state.who,
        "log": ",".join(request.app.state.log),
        "n": str(request.app.state.counts["asked"]),
    }
