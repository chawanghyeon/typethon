from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origin_regex=r"https://.*\.example\.com")


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
