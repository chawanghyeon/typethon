import os

from fastapi import FastAPI

from typethon import inout


def make_untyped(title) -> FastAPI:
    app = FastAPI(title=title)
    return app


def make_changing(names: inout[list[str]]) -> FastAPI:
    app = FastAPI()
    names.append("app")
    return app


def make_with_default(title: str = os.getenv("TITLE", "shop")) -> FastAPI:
    app = FastAPI(title=title)
    return app


def make_titled(title: str) -> FastAPI:
    app = FastAPI(title=title)
    return app


def make_twice() -> FastAPI:
    app = FastAPI()
    return app


names = ["first"]
untyped = make_untyped("shop")
changing = make_changing(names)
default = make_with_default()
titled = make_titled("shop", "again")
first = make_twice()
second = make_twice()
