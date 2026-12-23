from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel

app = FastAPI()


class UnicornException(Exception):
    def __init__(self, name: str) -> None:
        self.name: str = name


class Item(BaseModel):
    title: str
    size: int


@app.exception_handler(UnicornException)
async def unicorn_exception_handler(request: Request, exc: UnicornException) -> JSONResponse:
    return JSONResponse(
        status_code=418, content={"message": f"Oops! {exc.name} did something. There goes a rainbow..."}
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> PlainTextResponse:
    return PlainTextResponse(f"{len(exc.errors())} validation errors at {request.url.path}", status_code=400)


@app.get("/unicorns/{name}")
async def read_unicorn(name: str) -> dict[str, str]:
    if name == "yolo":
        raise UnicornException(name=name)
    return {"unicorn_name": name}


@app.get("/items/{item_id}")
async def read_item(item_id: int) -> dict[str, int]:
    if item_id == 3:
        raise HTTPException(status_code=418, detail="Nope! I don't like 3.")
    if item_id == 4:
        raise HTTPException(status_code=404, detail="Item not found", headers={"X-Error": "There goes my error"})
    if item_id == 5:
        raise HTTPException(status_code=400, detail="bad", headers={"X-Error": "one", "X-Other": "two"})
    return {"item_id": item_id}


@app.get("/detail/{kind}")
async def detail(kind: str) -> dict[str, str]:
    if kind == "dict":
        raise HTTPException(status_code=409, detail={"code": 7, "reason": "conflict"})
    if kind == "list":
        raise HTTPException(status_code=422, detail=["a", "b"])
    if kind == "empty":
        raise HTTPException(status_code=400)
    if kind == "none":
        raise HTTPException(status_code=204)
    if kind == "unicode":
        raise HTTPException(status_code=400, detail="한글 ✓")
    return {"kind": kind}


@app.post("/items/")
async def create_item(item: Item) -> Item:
    return item
