from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

app = FastAPI()
both = FastAPI()


class Missing(Exception):
    pass


class Loud(Exception):
    pass


@app.exception_handler(HTTPException)
async def on_http(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.exception_handler(Missing)
async def on_missing(request: Request, exc: Missing) -> JSONResponse:
    raise HTTPException(status_code=404, detail="missing")


@app.exception_handler(Loud)
async def on_loud(request: Request, exc: Loud) -> JSONResponse:
    raise RuntimeError("the handler failed")


@app.exception_handler(Exception)
async def on_any(request: Request, exc: Exception) -> PlainTextResponse:
    return PlainTextResponse(f"last: {exc}", status_code=500)


def checked() -> Iterator[str]:
    try:
        yield "ok"
    except ValueError as e:
        raise HTTPException(status_code=400, detail="bad value") from e


@app.get("/items/{item_id}")
async def read_item(item_id: int) -> dict[str, int]:
    if item_id == 3:
        raise HTTPException(status_code=404, detail="no item")
    if item_id == 4:
        raise StarletteHTTPException(status_code=404, detail="no starlette item")
    if item_id == 5:
        raise Missing()
    if item_id == 6:
        raise Loud()
    return {"item_id": item_id}


@app.get("/checked/{n}")
async def read_checked(n: int, c: Annotated[str, Depends(checked)]) -> dict[str, int]:
    if n < 0:
        raise ValueError("negative")
    return {"n": n}


@app.get("/caught/{n}")
async def caught(n: int) -> dict[str, str]:
    try:
        if n == 0:
            raise StarletteHTTPException(status_code=410, detail="starlette")
        raise HTTPException(status_code=410, detail="fastapi")
    except HTTPException as exc:
        return {"caught": str(exc.detail)}


@both.exception_handler(HTTPException)
async def both_own(request: Request, exc: HTTPException) -> PlainTextResponse:
    return PlainTextResponse(f"own: {exc.detail}", status_code=exc.status_code)


@both.exception_handler(StarletteHTTPException)
async def both_router(request: Request, exc: StarletteHTTPException) -> PlainTextResponse:
    return PlainTextResponse(f"router: {exc.detail}", status_code=exc.status_code)


@both.exception_handler(418)
async def both_teapot(request: Request, exc: StarletteHTTPException) -> PlainTextResponse:
    raise HTTPException(status_code=409, detail="from the teapot")


@both.get("/raise/{code}")
async def both_raise(code: int) -> dict[str, int]:
    raise HTTPException(status_code=code, detail="raised")


app.mount("/both", both)
