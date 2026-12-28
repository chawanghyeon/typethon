from fastapi import FastAPI

from typethon import own


class Settings:
    def __init__(self, title: str, tags: own[list[str]]) -> None:
        self.title: str = title
        self.tags: list[str] = tags


SETTINGS = Settings("Shop", ["a", "b"])


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title=settings.title)
    count = len(settings.tags)

    @app.get("/count")
    def counted() -> int:
        return count

    return app


app = create_app(SETTINGS)


@app.get("/title")
def title() -> str:
    return SETTINGS.title
