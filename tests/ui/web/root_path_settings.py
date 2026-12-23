from fastapi import FastAPI
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    root_path: str = "/api"


settings = Settings()
app = FastAPI(root_path=settings.root_path)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
