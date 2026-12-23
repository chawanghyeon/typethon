from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    origins: list[str] = []
    origin_regex: str = "https://.*"


settings = Settings()
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_origin_regex=settings.origin_regex)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
