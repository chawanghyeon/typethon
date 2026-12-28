from datetime import date

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    name: str
    made: date


ITEM = Item(name="pen", made=date(2024, 1, 2))


@app.get("/encoded")
async def encoded() -> JSONResponse:
    return JSONResponse({"item": jsonable_encoder(ITEM), "count": 1})


@app.get("/model")
async def model() -> JSONResponse:
    return JSONResponse({"item": ITEM})


@app.get("/shown")
async def shown() -> dict[str, date]:
    return {"made": ITEM.made}


@app.get("/detail")
async def detail() -> str:
    raise HTTPException(status_code=409, detail={"made": ITEM.made})


@app.websocket("/sent")
async def sent(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.send_json(ITEM)
