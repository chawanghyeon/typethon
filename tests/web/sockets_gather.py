import asyncio

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()
WAITING: dict[int, list[str]] = {}
LAST: list[int] = [0]
CHANGED = asyncio.Event()


def push(text: str) -> None:
    global WAITING
    for number in list(WAITING):
        WAITING[number].append(text)
        CHANGED.set()
        CHANGED.clear()


async def deliver(websocket: WebSocket, number: int) -> None:
    global WAITING
    while number in WAITING:
        if WAITING[number]:
            text = WAITING[number].pop(0)
            await websocket.send_text(text)
        else:
            await CHANGED.wait()


async def listen(websocket: WebSocket, number: int) -> None:
    global WAITING
    try:
        while True:
            text = await websocket.receive_text()
            push("x" * 3_000_000 if text == "large" else f"{text}!")
    except WebSocketDisconnect:
        del WAITING[number]
        CHANGED.set()
        CHANGED.clear()


@app.websocket("/ws")
async def talk(websocket: WebSocket) -> None:
    global LAST
    global WAITING
    await websocket.accept()
    LAST[0] += 1
    number = LAST[0]
    WAITING[number] = []
    await asyncio.gather(listen(websocket, number), deliver(websocket, number))
