from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware

app = FastAPI()
app.add_middleware(GZipMiddleware, minimum_size=500, compresslevel=10)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
