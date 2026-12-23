import asyncio

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()


@app.websocket("/closed/{code}")
async def closed(websocket: WebSocket, code: int) -> None:
    await websocket.accept()
    await websocket.close(code=code, reason="no")


@app.websocket("/closed-early")
async def closed_early(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.close(code=4002)
    await asyncio.sleep(1.5)


@app.websocket("/left")
async def left(websocket: WebSocket) -> None:
    await websocket.accept()


@app.websocket("/asleep")
async def asleep(websocket: WebSocket) -> None:
    await websocket.accept()
    await asyncio.sleep(1.5)


async def wait_for_text(websocket: WebSocket) -> None:
    try:
        await websocket.receive_text()
    except WebSocketDisconnect as error:
        print(f"the reader saw {error.code}")


@app.websocket("/two-tasks")
async def two_tasks(websocket: WebSocket) -> None:
    await websocket.accept()
    reader = asyncio.create_task(wait_for_text(websocket))
    await asyncio.sleep(0)
    await websocket.close(code=4003)
    await reader
