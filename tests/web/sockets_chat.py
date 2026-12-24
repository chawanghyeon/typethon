from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()

ACTIVE: list[WebSocket] = []


async def connect(websocket: WebSocket) -> None:
    global ACTIVE
    await websocket.accept(subprotocol=None, headers=[(b"x-room", b"main")])
    ACTIVE.append(websocket)


async def broadcast(message: str) -> None:
    for connection in list(ACTIVE):
        await connection.send_text(message)


@app.websocket("/ws/{client_id}")
async def chat(websocket: WebSocket, client_id: int) -> None:
    global ACTIVE
    await connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            await websocket.send_text(f"You wrote: {data}")
            await broadcast(f"Client #{client_id} says: {data}")
    except WebSocketDisconnect:
        ACTIVE.remove(websocket)
        await broadcast(f"Client #{client_id} left the chat")
