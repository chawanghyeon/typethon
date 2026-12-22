from fastapi import FastAPI, WebSocket
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str


@app.websocket("/ws")
async def socket(websocket: WebSocket, item: Item) -> None:
    await websocket.accept()
