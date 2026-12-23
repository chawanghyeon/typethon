from fastapi import FastAPI, WebSocket
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["good.example", "www.moved.example", "*.wild.example"])
secure = FastAPI()
secure.add_middleware(HTTPSRedirectMiddleware)


@app.websocket("/ws")
async def ws(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.send_text("hi")
    await websocket.close()


@secure.websocket("/ws")
async def secure_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.close()


app.mount("/secure", secure)
