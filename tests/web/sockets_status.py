from typing import Annotated

from fastapi import Depends, FastAPI, WebSocket, WebSocketException, status

app = FastAPI()


async def need_token(token: str | None = None) -> str:
    if token is None:
        raise WebSocketException(code=status.WS_1008_POLICY_VIOLATION)
    return token


@app.websocket("/ws")
async def endpoint(websocket: WebSocket, token: Annotated[str, Depends(need_token)]) -> None:
    await websocket.accept()
    await websocket.send_text(token)
    await websocket.close(code=status.WS_1000_NORMAL_CLOSURE)


@app.websocket("/after")
async def after(websocket: WebSocket) -> None:
    await websocket.accept()
    raise WebSocketException(code=status.WS_1011_INTERNAL_ERROR, reason="oops")
