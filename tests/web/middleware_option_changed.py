from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp


class Limits:
    def __init__(self) -> None:
        self.size: int = 3


LIMITS = Limits()


class Limited(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, size: int) -> None:
        super().__init__(app)
        self.size: int = size

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers["x-size"] = str(self.size)
        return response


app = FastAPI()
app.add_middleware(Limited, size=LIMITS.size)


@app.post("/size/{size}")
async def resize(size: int) -> dict[str, int]:
    global LIMITS
    LIMITS.size = size
    return {"size": LIMITS.size}


@app.get("/size")
async def read_size() -> dict[str, int]:
    return {"size": LIMITS.size}
