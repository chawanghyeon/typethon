import uvicorn
from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI()

    @app.get("/")
    def root() -> str:
        return "root"

    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run("run_factory:create_app", factory=True)
