from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

app = FastAPI()
MADE = 0


class Numbered(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, label: str) -> None:
        global MADE
        super().__init__(app)
        MADE += 1
        self.label: str = f"{label} {MADE}"

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers["x-made"] = self.label
        return response


app.add_middleware(Numbered, label="number")


@app.get("/made")
async def made() -> dict[str, int]:
    return {"made": MADE}
