from datetime import datetime

from fastapi import FastAPI
from pydantic import BaseModel, SecretStr

app = FastAPI()


class Size(BaseModel):
    width: int = 1
    height: int = 2


class Settings(BaseModel):
    limits: dict[str, int] = {"low": 1, "high": 2}
    shift: float = 0.0
    since: datetime = datetime.fromisoformat("2024-01-01T00:00:00+00:00")
    size: Size = Size()
    name: str = "x"


class Login(BaseModel):
    user: str = "ann"
    key: SecretStr = SecretStr("old")


@app.post("/settings", response_model_exclude_defaults=True, include_in_schema=False)
async def settings(given: Settings) -> Settings:
    return given


@app.post("/login", response_model_exclude_defaults=True, include_in_schema=False)
async def login(given: Login) -> Login:
    return given


@app.post("/given", response_model_exclude_unset=True)
async def given(size: Size) -> Size:
    return size


@app.post("/same")
async def same(size: Size) -> dict[str, bool]:
    return {"same": size == Size()}
