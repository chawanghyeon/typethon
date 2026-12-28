from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import JSONResponse

app = FastAPI()
inner = FastAPI()


class Busy(Exception):
    pass


@app.exception_handler(Busy)
async def busy(request: Request, exc: Busy) -> JSONResponse:
    return JSONResponse(status_code=418, content={"busy": str(exc), "path": request.url.path})


@app.exception_handler(409)
async def taken(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=409, content={"taken": exc.detail})


@inner.exception_handler(Busy)
async def inner_busy(request: Request, exc: Busy) -> JSONResponse:
    return JSONResponse(status_code=503, content={"inner": str(exc)})


async def need_token(token: str | None = None) -> str:
    if token is None:
        raise HTTPException(status_code=401, detail="who are you", headers={"WWW-Authenticate": "Bearer"})
    return token


@app.websocket("/guarded")
async def guarded(websocket: WebSocket, token: Annotated[str, Depends(need_token)]) -> None:
    await websocket.accept()
    await websocket.send_text(token)
    await websocket.close()


@app.websocket("/ws/{kind}")
async def ws(websocket: WebSocket, kind: str) -> None:
    if kind == "busy":
        raise Busy("later")
    if kind == "taken":
        raise HTTPException(status_code=409, detail="seat 3")
    await websocket.accept()
    raise HTTPException(status_code=400, detail="too late")


@inner.websocket("/ws/{kind}")
async def inner_ws(websocket: WebSocket, kind: str) -> None:
    if kind == "busy":
        raise Busy("inside")
    raise HTTPException(status_code=403, detail=kind)


app.mount("/inner", inner)
