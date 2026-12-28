import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles


def create_app(debug: bool) -> FastAPI:
    app = FastAPI()
    if debug:
        app.mount("/static", StaticFiles(directory="static"), name="static")
    return app


app = create_app(os.getenv("DEBUG") == "1")

for path in ("/a", "/b"):

    @app.get(path)
    def read() -> str:
        return "read"
