import os

import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


def main() -> None:
    uvicorn.run(app, port=8000, log_level=os.environ["LEVEL"])


if __name__ == "__main__":
    main()
