from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import ASGIApp

from typethon import inout


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="tests/web/data/edge.env", env_prefix="TT_EDGE_", extra="ignore")

    origins: list[str] = []
    headers: list[str] = ["X-Token"]
    hosts: list[str] = ["*"]
    credentials: bool = True
    secret: str = "unset"
    age: int = 900
    secure: bool = False
    domain: str | None = None
    minimum: int = 500
    stage: str = "none"


settings = Settings()


class Tagged(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, stage: str, label: str, size: int = 1) -> None:
        super().__init__(app)
        self.stage: str = stage
        self.label: str = label
        self.size: int = size

    async def dispatch(self, request: inout[Request], call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["x-tag"] = f"{self.stage} {self.label} {self.size}"
        return response


app = FastAPI()
app.add_middleware(Tagged, stage=settings.stage, label=settings.stage.upper() + "!", size=3)
app.add_middleware(GZipMiddleware, minimum_size=settings.minimum, exclude_content_types=("text/csv",))
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret,
    max_age=settings.age,
    same_site="strict",
    https_only=settings.secure,
    domain=settings.domain,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[*settings.origins, "https://c.example"],
    allow_origin_regex=r"https://.*\.preview\.example",
    allow_methods=["GET", "POST"],
    allow_headers=settings.headers,
    allow_credentials=settings.credentials,
    expose_headers=["x-tag"],
    max_age=settings.age // 3,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.hosts)


@app.get("/ping")
async def ping() -> dict[str, str]:
    return {"ping": "pong"}


@app.get("/long")
async def long() -> dict[str, str]:
    return {"text": "again and " * 40}


@app.get("/csv")
async def csv() -> Response:
    return Response("1,2,3\n" * 40, media_type="text/csv")


@app.get("/login/{name}")
async def login(name: str, request: inout[Request]) -> dict[str, str]:
    request.session["name"] = name
    return {"logged_in": name}


@app.get("/whoami")
async def whoami(request: Request) -> dict[str, str]:
    name: str = request.session.get("name", "nobody")
    return {"name": name}


@app.get("/logout")
async def logout(request: inout[Request]) -> dict[str, str]:
    request.session.clear()
    return {"logged_out": "yes"}
