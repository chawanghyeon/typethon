import asyncio

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect

app = FastAPI()
log: list[str] = []


async def one_message(websocket: WebSocket, name: str) -> None:
    global log
    try:
        text = await websocket.receive_text()
        log.append(f"{name} got {text}")
    except WebSocketDisconnect as e:
        log.append(f"{name} left {e.code}")


@app.websocket("/ws")
async def ws(websocket: WebSocket) -> None:
    global log
    await websocket.accept()
    late = asyncio.create_task(one_message(websocket, "late"))
    await asyncio.sleep(0)
    late.cancel()
    names = ("first", "second", "third", "fourth")
    await asyncio.gather(*[one_message(websocket, name) for name in names])
    log.append("all done")


@app.get("/run")
async def run(request: Request) -> dict[str, str]:
    host = request.headers["host"]
    reader, writer = await asyncio.open_connection("127.0.0.1", int(host.rpartition(":")[2]))
    head = f"GET /ws HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
    writer.write(head.encode() + b"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n")
    await writer.drain()
    answer = (await reader.readuntil(b"\r\n\r\n")).decode()
    await asyncio.sleep(0.2)
    writer.write(b"\x81\x83\x00\x00\x00\x00one\x81\x83\x00\x00\x00\x00two")
    await writer.drain()
    await asyncio.sleep(0.2)
    writer.write(b"\x88\x82\x00\x00\x00\x00\x03\xe8")
    await writer.drain()
    rest = await asyncio.wait_for(reader.read(), 5)
    writer.close()
    return {"status": answer.split(" ")[1], "rest": rest.hex()}


@app.get("/log")
async def read_log() -> list[str]:
    return log.copy()
