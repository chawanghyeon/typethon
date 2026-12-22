from collections.abc import AsyncIterable

from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI()


@app.get("/numbers", response_class=JSONResponse)
async def numbers() -> AsyncIterable[int]:
    yield 1
