from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, Header, WebSocket, WebSocketDisconnect, WebSocketException

app = FastAPI()


async def need_token(token: str | None = None) -> str:
    if token != "secret":
        raise WebSocketException(code=1008, reason="bad token")
    return token


@app.websocket("/echo")
async def echo(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            text = await websocket.receive_text()
            await websocket.send_text(f"echo: {text}")
    except WebSocketDisconnect:
        return


@app.websocket("/bytes")
async def blobs(websocket: WebSocket) -> None:
    await websocket.accept()
    async for data in websocket.iter_bytes():
        await websocket.send_bytes(data + b"!")


@app.websocket("/items/{item_id}/{room}")
async def items(
    websocket: WebSocket,
    item_id: int,
    room: str,
    q: int = 0,
    agent: Annotated[str | None, Header()] = None,
    session: Annotated[str | None, Cookie()] = None,
) -> None:
    await websocket.accept(subprotocol=None)
    await websocket.send_text(f"{item_id} {room} {q} {agent} {session}")
    await websocket.close(code=1000, reason="done")


@app.websocket("/guarded")
async def guarded(websocket: WebSocket, token: Annotated[str, Depends(need_token)]) -> None:
    await websocket.accept()
    await websocket.send_text(token)
    await websocket.close()


@app.websocket("/refuse")
async def refuse(websocket: WebSocket) -> None:
    await websocket.close(code=1008)


@app.websocket("/after")
async def after(websocket: WebSocket) -> None:
    await websocket.accept()
    raise WebSocketException(code=1011, reason="oops")
