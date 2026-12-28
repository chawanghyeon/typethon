import os

from fastapi import FastAPI

VISITS = 0


async def make_later() -> FastAPI:
    app = FastAPI()
    return app


def make_either(fast: bool) -> FastAPI:
    app = FastAPI()
    if fast:
        return app
    return FastAPI(title="slow")


def make_with_class() -> FastAPI:
    app = FastAPI()
    prefix = "/v1"

    class Paths:
        def root(self) -> str:
            return prefix

    @app.get("/")
    def root() -> str:
        return Paths().root()

    return app


def make_with_two_values() -> FastAPI:
    app = FastAPI()
    name = "shop"
    name = os.getenv("NAME", name)

    @app.get("/")
    def root() -> str:
        return name

    return app


def make_counting() -> FastAPI:
    app = FastAPI()
    visits = 0

    @app.get("/")
    def root() -> int:
        nonlocal visits
        visits += 1
        return visits

    return app


def make_global() -> FastAPI:
    global VISITS
    app = FastAPI()
    VISITS = 1
    return app


either = make_either(True)
classes = make_with_class()
values = make_with_two_values()
counting = make_counting()
changed = make_global()
