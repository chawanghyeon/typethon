from fastapi import FastAPI, WebSocket

app = FastAPI()


@app.websocket("/ws")
async def socket(websocket: WebSocket) -> None:
    await websocket.accept()
    print(await websocket.receive_json())
