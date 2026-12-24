from typing import Self

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from typethon import inout


class ConnectionManager:
    def __init__(self) -> None:
        self.active: dict[str, WebSocket] = {}

    async def connect(self: inout[Self], name: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active[name] = websocket

    def disconnect(self: inout[Self], name: str) -> None:
        del self.active[name]

    async def send_to(self, name: str, message: str) -> bool:
        if name not in self.active:
            return False
        await self.active[name].send_text(message)
        return True

    async def broadcast(self, message: str) -> None:
        for connection in list(self.active.values()):
            await connection.send_text(message)


manager = ConnectionManager()
app = FastAPI()


@app.get("/names")
async def names() -> list[str]:
    return list(manager.active)


@app.websocket("/ws/{name}")
async def chat(websocket: WebSocket, name: str) -> None:
    global manager
    await manager.connect(name, websocket)
    try:
        while True:
            target = await websocket.receive_text()
            sent = await manager.send_to(target, f"{name} greets you")
            await manager.broadcast(f"{target} was {'greeted' if sent else 'away'}")
    except WebSocketDisconnect:
        manager.disconnect(name)
