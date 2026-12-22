from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool

app = FastAPI()


def slow() -> int:
    return 1


@app.get("/")
async def root() -> dict[str, int]:
    return {"value": await run_in_threadpool(slow)}
