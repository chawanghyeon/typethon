from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware import Middleware
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class Stamp(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.headers.get("x-block") == "stamp":
            return JSONResponse({"blocked": "stamp"}, status_code=403)
        response = await call_next(request)
        response.headers["x-stamp"] = "class"
        return response


async def listed(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if request.headers.get("x-block") == "listed":
        return JSONResponse({"blocked": "listed"}, status_code=403)
    response = await call_next(request)
    response.headers["x-listed"] = "function"
    return response


app = FastAPI(
    middleware=[
        Middleware(CORSMiddleware, allow_origins=["https://a.example"], allow_methods=["GET"]),
        Middleware(Stamp),
        Middleware(BaseHTTPMiddleware, dispatch=listed),
    ]
)


@app.middleware("http")
async def decorated(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if request.headers.get("x-block") == "decorated":
        return JSONResponse({"blocked": "decorated"}, status_code=403)
    response = await call_next(request)
    response.headers["x-decorated"] = "decorator"
    return response


class Late(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.headers.get("x-block") == "late":
            return JSONResponse({"blocked": "late"}, status_code=403)
        response = await call_next(request)
        response.headers["x-late"] = "added"
        return response


app.add_middleware(Late)


@app.get("/ping")
async def ping() -> dict[str, str]:
    return {"ping": "pong"}
