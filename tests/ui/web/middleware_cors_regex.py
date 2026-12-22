from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

PATTERN = r"https://.*\.example\.com"

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origin_regex=PATTERN)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
