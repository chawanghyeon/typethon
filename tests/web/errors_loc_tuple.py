from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    tags: list[int]


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError) -> Response:
    if request.url.path.startswith("/json"):
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})
    message = ""
    for error in exc.errors():
        message += f"Field: {error['loc']}, Error: {error['msg']}\n"
        message += f"loc: {error['loc']!r} {error['loc']!s} {len(error['loc'])} {error['loc'][0]}\n"
        message += f"first: {error['loc'][0]!r} last: {error['loc'][-1]!r}\n"
    first = exc.errors()[0]
    message += f"error: {first['type']} {first['loc']}\n"
    message += f"all: {exc.errors()}\n"
    return PlainTextResponse(message, status_code=422)


@app.get("/items/{item_id}")
async def read_item(item_id: int, limit: int = 1) -> dict[str, int]:
    return {"item_id": item_id, "limit": limit}


@app.post("/items")
async def make_item(item: Item) -> Item:
    return item


@app.get("/json/{item_id}")
async def json_item(item_id: int) -> dict[str, int]:
    return {"item_id": item_id}
