import os

import uvicorn
from fastapi import FastAPI

app = FastAPI()


def default_port() -> str:
    return "8127"


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


def main() -> None:
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", default_port())))


if __name__ == "__main__":
    main()
