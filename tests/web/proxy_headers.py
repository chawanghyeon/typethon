from fastapi import FastAPI, Request, WebSocket
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware

app = FastAPI()
secure = FastAPI()
secure.add_middleware(HTTPSRedirectMiddleware)


@app.get("/seen")
async def seen(request: Request) -> dict[str, str]:
    return {
        "url": str(request.url),
        "base": str(request.base_url),
        "route": str(request.url_for("slashed")),
        "scheme": request.scope["scheme"],
        "type": request.scope["type"],
        "client": request.client.host,
    }


@app.get("/slashed/")
async def slashed() -> dict[str, str]:
    return {"slashed": "yes"}


@app.websocket("/ws")
async def ws(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.send_text(str(websocket.url))
    await websocket.send_text(websocket.client.host)
    await websocket.close()


@secure.get("/x")
async def read() -> dict[str, str]:
    return {"x": "y"}


@secure.websocket("/ws")
async def secure_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.close()


app.mount("/secure", secure)
