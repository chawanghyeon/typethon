import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import APIRouter, Depends, FastAPI, HTTPException

router = APIRouter(prefix="/items")


class Store:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.counts: dict[str, int] = {}

    def add(self, name: str) -> int:
        with self._lock:
            self.counts[name] = self.counts.get(name, 0) + 1
            return self.counts[name]


def limit(n: int = 10) -> int:
    if n > 100:
        raise HTTPException(status_code=400, detail="too many")
    return n


@router.get("/{name}")
def read(name: str, n: int = Depends(limit)) -> dict[str, int]:
    return {name: n + "1"}


def create_app(store: Store) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield

    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    unused: int = "a"

    @app.post("/add/{name}")
    def add(name: str) -> int:
        return store.add(name)

    return app


if __name__ == "__main__":
    uvicorn.run(create_app(Store()))
