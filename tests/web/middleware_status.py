from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

app = FastAPI()

counts: dict[str, int] = {}


def count(method: str, path: str, status: int) -> None:
    global counts
    key = f"{method} {path} {status}"
    counts[key] = counts.get(key, 0) + 1


class Counting(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        count(request.method, request.url.path, response.status_code)
        response.headers["x-status"] = str(response.status_code)
        if response.status_code == 203:
            response.status_code = 200
        return response


app.add_middleware(Counting)


def accept(response: Response, late: bool = False) -> str:
    before = "unset" if response.status_code is None else "set"
    if late:
        response.status_code = 202
    return before


def reject(response: Response) -> None:
    response.status_code = 409


@app.get("/plain")
async def plain() -> dict[str, str]:
    return {"plain": "yes"}


@app.get("/missing")
async def missing() -> dict[str, str]:
    raise HTTPException(status_code=404, detail="no such thing")


@app.get("/accepted")
async def accepted(before: Annotated[str, Depends(accept)], response: Response) -> dict[str, str]:
    now = response.status_code
    return {"before": before, "now": "unset" if now is None else str(now)}


@app.get("/refused")
async def refused(response: Response) -> dict[str, str]:
    reject(response)
    return {"refused": "yes"}


@app.get("/made")
async def made() -> JSONResponse:
    response = JSONResponse({"made": "yes"}, status_code=201)
    response.headers["x-next"] = str(response.status_code + 1)
    return response


@app.get("/default")
async def default() -> PlainTextResponse:
    response = PlainTextResponse("made")
    return PlainTextResponse(f"{response.status_code}", status_code=203)


@app.get("/counts")
async def counted() -> dict[str, int]:
    return counts
