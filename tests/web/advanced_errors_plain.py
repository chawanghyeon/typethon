from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

app = FastAPI()


class Item(BaseModel):
    title: str
    size: int


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> PlainTextResponse:
    return PlainTextResponse(str(exc.detail), status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return await request_validation_exception_handler(request, exc)


@app.get("/items/{item_id}")
async def read_item(item_id: int) -> dict[str, int]:
    if item_id == 3:
        raise HTTPException(status_code=418, detail="Nope! I don't like 3.")
    return {"item_id": item_id}


@app.get("/detail/{kind}")
async def detail(kind: str) -> dict[str, str]:
    if kind == "dict":
        raise HTTPException(status_code=409, detail={"code": 7, "reason": "conflict"})
    if kind == "list":
        raise HTTPException(status_code=400, detail=["a", "b"])
    if kind == "headers":
        raise HTTPException(status_code=401, detail="Not allowed", headers={"WWW-Authenticate": "Bearer"})
    return {"kind": kind}


@app.post("/items/")
async def create_item(item: Item) -> Item:
    return item
