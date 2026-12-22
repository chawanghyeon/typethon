from fastapi import FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.requests import Request

app = FastAPI()


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": str(exc), "path": request.url.path})


@app.exception_handler(KeyError)
def key_error_handler(request: Request, exc: KeyError) -> PlainTextResponse:
    return PlainTextResponse(f"missing {exc}", status_code=404)


@app.get("/number/{text}")
async def number(text: str) -> dict[str, int]:
    return {"value": int(text)}


@app.get("/lookup/{key}")
async def lookup(key: str) -> dict[str, int]:
    table = {"a": 1, "b": 2}
    return {"value": table[key]}


@app.get("/raise/{kind}")
async def raised(kind: str) -> dict[str, str]:
    if kind == "value":
        raise ValueError("bad " + kind)
    return {"kind": kind}


@app.get("/items/{item_id}")
async def item(item_id: int) -> dict[str, int]:
    return {"id": item_id}
