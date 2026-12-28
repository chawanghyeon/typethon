import uvicorn
from fastapi import FastAPI


def create_app(title: str) -> FastAPI:
    app = FastAPI(title=title)

    @app.get("/")
    def root() -> dict[str, str]:
        return {"status": "ok"}

    return app


def main() -> None:
    title = input("title: ")
    uvicorn.run(create_app(title), port=8000)


if __name__ == "__main__":
    main()
