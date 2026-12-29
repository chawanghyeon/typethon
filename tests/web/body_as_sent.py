from typing import Annotated

from fastapi import Body, FastAPI, Request

app = FastAPI()


@app.post("/text")
async def text(text: Annotated[str, Body()]) -> dict[str, str]:
    return {"text": text}


@app.post("/maybe")
async def maybe(text: Annotated[str | None, Body()] = None) -> dict[str, str | None]:
    return {"text": text}


@app.post("/data")
async def data(data: Annotated[bytes, Body()]) -> dict[str, int]:
    return {"size": len(data)}


@app.post("/raw")
async def raw(request: Request) -> dict[str, str]:
    body = await request.body()
    return {"text": body.decode(), "size": str(len(body))}


@app.post("/hex")
async def shown(request: Request) -> str:
    return (await request.body()).hex()
