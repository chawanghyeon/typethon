import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


def serve() -> None:
    """Start the server."""
    uvicorn.run(app, host="127.0.0.1", port=8126)


def start() -> None:
    serve()


def main() -> None:
    """The command of the package."""
    start()


if __name__ == "__main__":
    main()
