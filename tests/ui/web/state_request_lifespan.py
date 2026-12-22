from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[dict[str, str]]:
    yield {"label": "ready"}


app = FastAPI(lifespan=lifespan)


@app.get("/")
async def read(request: Request) -> dict[str, str]:
    request.state.label = "changed"
    return {"label": request.state.label}
