import asyncio

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect

app = FastAPI()
log: list[str] = []


@app.websocket("/ws/{late}")
async def ws(websocket: WebSocket, late: bool) -> None:
    global log
    await websocket.accept()
    try:
        while True:
            log.append(await websocket.receive_text())
    except WebSocketDisconnect as e:
        log.append(f"left {e.code}")
    if late:
        await asyncio.sleep(0.1)
    try:
        await websocket.close()
        log.append("closed")
    except WebSocketDisconnect as e:
        log.append(f"close raised {e.code}")


@app.get("/run/{late}")
async def run(request: Request, late: str) -> dict[str, str]:
    host = request.headers["host"]
    reader, writer = await asyncio.open_connection("127.0.0.1", int(host.rpartition(":")[2]))
    head = f"GET /ws/{late} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
    writer.write(head.encode() + b"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n")
    await writer.drain()
    answer = (await reader.readuntil(b"\r\n\r\n")).decode()
    writer.write(b"\x81\x82\x00\x00\x00\x00hi")
    await writer.drain()
    await asyncio.sleep(0.1)
    writer.write(b"\x88\x82\x00\x00\x00\x00\x03\xe8")
    await writer.drain()
    rest = await asyncio.wait_for(reader.read(), 5)
    writer.close()
    return {"status": answer.split(" ")[1], "rest": rest.hex()}


@app.get("/log")
async def read_log() -> list[str]:
    return log.copy()
