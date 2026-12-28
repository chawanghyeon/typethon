from fastapi import FastAPI


class Shelf:
    def __init__(self, items: list[str]) -> None:
        self.items = items


STEPS: list[str] = []
SHELVES = {"first": Shelf(["pen"])}


def create_app(names: list[str], shelves: dict[str, Shelf]) -> FastAPI:
    app = FastAPI()
    names.append("app")
    for shelf in shelves.values():
        shelf.items.append("cup")
    STEPS.append("made")

    @app.get("/")
    def root() -> str:
        return "root"

    return app


app = create_app(["first"], SHELVES)
