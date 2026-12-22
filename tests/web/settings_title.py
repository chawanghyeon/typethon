from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="tests/web/data/settings.env", env_prefix="TT_APP_", extra="ignore")

    app_name: str = "Awesome API"
    admin_email: str = "admin@example.com"
    version: str = "0.1.0"
    items_per_user: int = 50
    tags: list[str] = ["a", "b"]


class Limits(BaseModel):
    name: str
    limit: int


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = Settings()
app = FastAPI(title=settings.app_name, version=settings.version)


@app.get("/info")
async def info(config: Annotated[Settings, Depends(get_settings)]) -> dict[str, str]:
    return {"app_name": config.app_name, "admin_email": config.admin_email}


@app.get("/limits")
async def limits(config: Annotated[Settings, Depends(get_settings)]) -> Limits:
    return Limits(name=config.app_name, limit=config.items_per_user)


@app.get("/settings")
async def whole(config: Annotated[Settings, Depends(get_settings)]) -> Settings:
    return config
