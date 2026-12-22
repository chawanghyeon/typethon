from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI()


class Stamp(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers["x-stamp"] = "class"
        return response


@app.middleware("http")
async def timing(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    response.headers["x-seen"] = request.method
    return response


app.add_middleware(Stamp)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://a.example"],
    allow_methods=["GET", "POST"],
    allow_headers=["x-token"],
    allow_credentials=True,
    max_age=60,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["testserver", "*.example.org"])


@app.get("/ping")
async def ping() -> dict[str, str]:
    return {"ping": "pong"}
