from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from starlette.middleware.sessions import SessionMiddleware

app = FastAPI()
shop = FastAPI()
shop.add_middleware(SessionMiddleware, secret_key="not a real secret")


@app.middleware("http")
async def peeking(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if request.headers.get("x-peek") == "yes":
        user: str = request.session.get("user", "nobody")
        response = await call_next(request)
        response.headers["x-user"] = user
        return response
    return await call_next(request)


@shop.get("/who")
async def who(request: Request) -> dict[str, str]:
    user: str = request.session.get("user", "nobody")
    return {"shop": user}


@app.get("/who")
async def top_who(request: Request) -> dict[str, str]:
    user: str = request.session.get("user", "nobody")
    return {"top": user}


app.mount("/shop", shop)
