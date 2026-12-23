from fastapi import FastAPI
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="tests/web/data/edge.env", env_prefix="TT_EDGE_", extra="ignore")

    openapi_url: str = "/openapi.json"
    docs: bool = False
    stage: str = "none"


settings = Settings()

app = FastAPI(
    title=f"Shop ({settings.stage})",
    openapi_url=settings.openapi_url,
    docs_url="/reference" if settings.docs else None,
    redoc_url=None if settings.docs else "/redoc",
)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "Hello World"}
