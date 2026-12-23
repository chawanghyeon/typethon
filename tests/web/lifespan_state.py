from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request


class Database:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.rows: list[str] = ["alpha", "beta"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[dict[str, Database]]:
    db = Database("main")
    label: str = "ready"
    yield {"db": db, "label": label}


app = FastAPI(lifespan=lifespan)


@app.get("/db")
async def read_db(request: Request) -> dict[str, str]:
    return {"name": request.state.db.name, "label": request.state.label}


@app.get("/rows")
async def rows(request: Request) -> list[str]:
    return request.state.db.rows


@app.post("/rows/{row}")
async def add_row(row: str, request: Request) -> list[str]:
    request.state.db.rows.append(row)
    return request.state.db.rows
