from collections import defaultdict
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI
from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "Awesome API"
    admin_email: str = "admin@example.com"
    tags: list[str] = ["a", "b"]


@lru_cache
def get_settings() -> Settings:
    return Settings()


app = FastAPI()
visits: defaultdict[str, int] = defaultdict(int)


@app.get("/info")
async def info(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, str]:
    global visits
    visits["info"] += 1
    return {"app_name": settings.app_name, "admin": settings.admin_email, "n": str(visits["info"])}


@app.get("/settings")
async def whole(settings: Annotated[Settings, Depends(get_settings)]) -> Settings:
    return settings


@app.get("/direct")
async def direct() -> list[str]:
    return get_settings().tags
