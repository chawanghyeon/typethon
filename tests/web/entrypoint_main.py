from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


def main() -> None:
    """Start the server."""
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8124, reload=False, workers=1)


if __name__ == "__main__":
    main()
