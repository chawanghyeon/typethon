from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

state: dict[str, str] = {}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    global state
    state["models"] = "loaded"
    state["count"] = "0"
    yield
    state.clear()


app = FastAPI(lifespan=lifespan)


@app.get("/state")
async def read_state() -> dict[str, str]:
    return state


@app.post("/bump")
async def bump() -> dict[str, str]:
    global state
    state["count"] = str(int(state["count"]) + 1)
    return state


@app.get("/models/{name}")
async def read_model(name: str) -> dict[str, str]:
    return {"name": name, "status": state.get("models", "missing")}
