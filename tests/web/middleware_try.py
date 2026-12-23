from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from typethon import inout


async def identify(request: inout[Request], x_user: Annotated[str, Header()] = "guest") -> None:
    request.state.user = x_user


app = FastAPI(dependencies=[Depends(identify)])


@app.middleware("http")
async def guarded(request: inout[Request], call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    try:
        response = await call_next(request)
    except ValueError as error:
        return JSONResponse({"caught": str(error)}, status_code=503)
    response.headers["x-user"] = request.state.user
    return response


@app.get("/ok")
async def ok() -> dict[str, str]:
    return {"ok": "yes"}


@app.get("/broken")
async def broken() -> dict[str, str]:
    raise ValueError("the store is closed")


@app.get("/refused")
async def refused() -> dict[str, str]:
    raise HTTPException(status_code=403, detail="not you")
