from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class Broken(Exception):
    def __init__(self, name: str) -> None:
        self.name: str = name


class Hidden(Exception):
    pass


async def not_found(request: Request, exc: StarletteHTTPException) -> PlainTextResponse:
    return PlainTextResponse(f"nothing at {request.url.path}", status_code=404)


async def on_broken(request: Request, exc: Broken) -> JSONResponse:
    return JSONResponse({"broken": exc.name}, status_code=500)


async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"errors": len(exc.errors())}, status_code=400)


app = FastAPI(exception_handlers={404: not_found, Broken: on_broken, RequestValidationError: invalid})


async def teapot(request: Request, exc: StarletteHTTPException) -> PlainTextResponse:
    return PlainTextResponse(f"teapot: {exc.detail}", status_code=418)


async def any_error(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"unexpected": "yes"}, status_code=500)


app.add_exception_handler(418, teapot)
app.add_exception_handler(Exception, any_error)


@app.get("/items/{item_id}")
async def read_item(item_id: int) -> dict[str, int]:
    if item_id == 1:
        raise HTTPException(status_code=404, detail="no item")
    if item_id == 2:
        raise HTTPException(status_code=418, detail="short and stout")
    if item_id == 3:
        raise Broken("three")
    if item_id == 4:
        raise Hidden()
    if item_id == 5:
        raise HTTPException(status_code=409, detail="conflict")
    return {"item_id": item_id}
