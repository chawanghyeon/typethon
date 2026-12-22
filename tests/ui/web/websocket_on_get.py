from fastapi import FastAPI, WebSocket

app = FastAPI()


@app.get("/items")
async def items(websocket: WebSocket) -> dict[str, str]:
    return {"a": "b"}
