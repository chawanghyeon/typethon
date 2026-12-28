from fastapi import FastAPI

COUNTS = {"pen": 1}


def create_app(names: list[str]) -> FastAPI:
    app = FastAPI()
    print(len(names))

    @app.get("/")
    def root() -> str:
        return "root"

    return app


app = create_app(COUNTS)
