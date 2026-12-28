import os
import sys

import uvicorn
from fastapi import FastAPI

app = FastAPI()
admin = FastAPI()


@app.get("/")
def root() -> dict[str, str]:
    return {"hello": "world"}


@admin.get("/")
def panel() -> dict[str, str]:
    return {"hello": "admin"}


def start(app: str) -> None:
    uvicorn.run(app)


def main() -> None:
    if "admin" in sys.argv:
        uvicorn.run(admin)
    elif "dev" in sys.argv:
        uvicorn.run(app, reload=os.getenv("RELOAD") == "1")
    elif "named" in sys.argv:
        start("main:app")
    else:
        uvicorn.run(app)


if __name__ == "__main__":
    main()
