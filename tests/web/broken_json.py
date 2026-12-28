import json
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket

app = FastAPI()


@app.post("/caught")
async def caught(request: Request) -> dict[str, str]:
    try:
        data: Any = await request.json()
    except json.JSONDecodeError as err:
        return {"error": err.msg, "at": f"{err.lineno}:{err.colno}:{err.pos}"}
    return {"read": json.dumps(data)}


@app.post("/turned")
async def turned(request: Request) -> dict[str, str]:
    try:
        data: dict[str, int] = await request.json()
    except ValueError as err:
        raise HTTPException(status_code=400, detail=f"bad json: {err}") from err
    return {"read": json.dumps(data)}


@app.websocket("/read")
async def read(websocket: WebSocket) -> None:
    await websocket.accept()
    for _ in range(3):
        try:
            data: Any = await websocket.receive_json()
        except json.JSONDecodeError as err:
            await websocket.send_text(f"{err.msg} at {err.pos}")
            continue
        await websocket.send_text(json.dumps(data))
    await websocket.close(code=1000, reason="done")
