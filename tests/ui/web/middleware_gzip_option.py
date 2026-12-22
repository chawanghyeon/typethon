from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware

app = FastAPI()
app.add_middleware(GZipMiddleware, window_bits=12)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
