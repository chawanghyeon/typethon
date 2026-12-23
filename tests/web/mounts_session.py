from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from starlette.middleware.sessions import SessionMiddleware

from typethon import inout

app = FastAPI()
shop = FastAPI()
shop.add_middleware(SessionMiddleware, secret_key="shop-test-secret", max_age=3600)


@app.middleware("http")
async def marked(request: inout[Request], call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    request.state.visits = 1
    response = await call_next(request)
    response.headers["x-visits"] = str(request.state.visits)
    return response


@app.get("/")
async def root(request: Request) -> dict[str, int]:
    return {"visits": request.state.visits}


@shop.get("/add/{item}")
async def add(item: str, request: inout[Request]) -> dict[str, int]:
    held: int = request.session.get(item, 0)
    request.session[item] = held + 1
    return {item: held + 1}


@shop.get("/basket")
async def basket(request: Request) -> dict[str, Any]:
    return {"tea": request.session.get("tea"), "size": len(request.session)}


app.mount("/shop", shop)
