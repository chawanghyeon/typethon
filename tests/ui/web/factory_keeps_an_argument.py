from typing import Self

from fastapi import FastAPI
from typethon import inout


class Store:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def add(self: inout[Self], name: str) -> int:
        self.counts[name] = self.counts.get(name, 0) + 1
        return self.counts[name]


def create_app(store: Store) -> FastAPI:
    app = FastAPI()

    @app.post("/count/{name}")
    def count(name: str) -> int:
        return store.add(name)

    return app


app = create_app(Store())
