from fastapi import FastAPI

first = FastAPI()
second = FastAPI()


@first.get("/")
async def read() -> dict[str, str]:
    return {"app": "first"}
