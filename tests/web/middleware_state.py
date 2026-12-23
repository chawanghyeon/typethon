from collections.abc import Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from typethon import inout

app = FastAPI()
sub = FastAPI()
app.state.seen = 0


@app.middleware("http")
async def identify(request: inout[Request], call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    user = request.headers.get("x-user")
    if user is None:
        user = "guest"
    request.state.user = user
    app.state.seen += 1
    if user == "blocked":
        return JSONResponse({"detail": "blocked"}, status_code=403)
    response = await call_next(request)
    response.headers["x-seen"] = str(app.state.seen)
    response.headers["x-for"] = request.state.user
    return response


@app.get("/me")
async def me(request: Request) -> dict[str, str]:
    return {"user": request.state.user}


@app.get("/fail")
async def fail() -> dict[str, str]:
    raise HTTPException(status_code=418, detail="teapot")


@sub.get("/deep")
async def deep(request: Request) -> dict[str, str]:
    return {"path": request.url.path}


app.mount("/sub", sub)
