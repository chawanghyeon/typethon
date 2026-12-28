from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Self

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from typethon import inout, own

router = APIRouter(prefix="/items", tags=["items"])
greeting = "hello"


class Item(BaseModel):
    name: str
    price: float = 1.0


class Store:
    def __init__(self, first: str) -> None:
        self.counts: dict[str, int] = {first: 1}

    def add(self: inout[Self], name: str) -> int:
        self.counts[name] = self.counts.get(name, 0) + 1
        return self.counts[name]


@router.get("/{name}")
def read(name: str) -> dict[str, str]:
    return {"name": name, "greeting": greeting}


def create_app(store: own[Store], title: str = "Shop", *, limit: int, debug: bool = False) -> FastAPI:
    """Make the app of the shop."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store.add("started")
        yield

    app = FastAPI(title=title, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["https://shop.example"])
    app.include_router(router)
    greeting = f"welcome to {title}"
    notes: list[str] = []
    for word in ("one", "two"):
        notes.append(word)
    if debug:
        notes.append("debug")

    def checked(n: int = limit) -> int:
        if n > limit:
            raise HTTPException(status_code=400, detail=f"more than {limit}")
        return n

    @app.middleware("http")
    async def tagged(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers["x-shop"] = title
        return response

    @app.get("/")
    def root() -> dict[str, str]:
        return {"greeting": greeting, "notes": ",".join(notes)}

    @app.post("/count/{name}")
    def count(name: str) -> int:
        return store.add(name)

    @app.get("/counts")
    def counts() -> dict[str, int]:
        return store.counts

    @app.get("/limited")
    def limited(n: Annotated[int, Depends(checked)]) -> int:
        return n

    @app.post("/items")
    async def create(item: Item) -> Item:
        return Item(name=item.name.upper(), price=item.price * 2)

    return app


app = create_app(Store("first"), limit=10)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
