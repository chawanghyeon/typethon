from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse


class Teapot(Exception):
    pass


app = FastAPI()


@app.exception_handler(Teapot)
async def teapot_handler(request: Request, exc: Teapot) -> JSONResponse:
    return JSONResponse(status_code=418, content={"path": request.url.path})


@app.get("/tea")
async def tea() -> dict[str, str]:
    raise Teapot()


@app.get("/forbidden")
async def forbidden() -> dict[str, str]:
    raise HTTPException(status_code=403, detail={"code": "no"}, headers={"X-Reason": "test"})


@app.get("/items")
async def items() -> dict[str, str]:
    return {"items": "none"}
