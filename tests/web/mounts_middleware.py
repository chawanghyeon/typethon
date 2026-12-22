from collections.abc import Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from starlette.middleware.base import BaseHTTPMiddleware

app = FastAPI()
sub = FastAPI()


class Gone(Exception):
    pass


@app.middleware("http")
async def outer(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    response.headers["x-outer"] = request.method
    return response


class Inner(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.headers.get("x-block") == "inner":
            return PlainTextResponse("blocked by inner", status_code=403)
        response = await call_next(request)
        response.headers["x-inner"] = "class"
        return response


@sub.middleware("http")
async def timing(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    response.headers["x-sub"] = request.method
    return response


sub.add_middleware(Inner)


@sub.exception_handler(Gone)
async def sub_gone(request: Request, exc: Gone) -> PlainTextResponse:
    return PlainTextResponse("gone in sub", status_code=410)


@app.get("/top")
async def top() -> dict[str, str]:
    return {"app": "main"}


@sub.get("/deep")
async def deep() -> dict[str, str]:
    return {"app": "sub"}


@sub.get("/gone")
async def gone() -> dict[str, str]:
    raise Gone()


@sub.get("/teapot")
async def teapot() -> dict[str, str]:
    raise HTTPException(status_code=418, detail="teapot")


app.mount("/sub", sub)
