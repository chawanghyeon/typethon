import os

import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


def main(port: int = 8000) -> None:
    uvicorn.run(app, host=os.environ["HOST"], port=port)


if __name__ == "__main__":
    main()
