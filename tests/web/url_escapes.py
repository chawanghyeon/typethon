from fastapi import FastAPI, Request, WebSocket
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware

app = FastAPI()
secure = FastAPI()
secure.add_middleware(HTTPSRedirectMiddleware)


@app.get("/files/{name}")
async def read(name: str, request: Request) -> dict[str, str]:
    return {"name": name, "path": request.url.path, "url": str(request.url), "scope": request.scope["path"]}


@app.get("/items/{name}/")
async def item(name: str) -> dict[str, str]:
    return {"name": name}


@app.websocket("/ws/{name}")
async def ws(websocket: WebSocket, name: str) -> None:
    await websocket.accept()
    await websocket.send_text(f"{name} {websocket.url.path}")
    await websocket.close()


@secure.get("/{name}")
async def kept(name: str) -> dict[str, str]:
    return {"name": name}


app.mount("/secure", secure)
