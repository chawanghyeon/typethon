from fastapi import FastAPI

app = FastAPI()
other = FastAPI()


@other.get("/")
async def read() -> dict[str, str]:
    return {"app": "other"}
