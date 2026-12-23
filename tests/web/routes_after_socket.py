from fastapi import FastAPI, Response, WebSocket
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    secret: str = "hidden"


@app.websocket("/ws")
async def ws(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.close()


@app.get("/plain")
async def plain() -> dict[str, int]:
    return {"a": 1}


@app.post("/made", status_code=201, response_model_exclude={"secret"})
async def made(item: Item) -> Item:
    return item


@app.get("/text", response_class=PlainTextResponse)
async def text() -> str:
    return "plain"


@app.get("/set")
async def changed(response: Response) -> Item:
    response.headers["x-set"] = "yes"
    return Item(name="set")


@app.delete("/gone", status_code=204)
async def gone() -> None:
    return None
