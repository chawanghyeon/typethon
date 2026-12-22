from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/items/{item_id}", name="item")
async def read_item(request: Request, item_id: int) -> dict[str, str]:
    return {"next": str(request.url_for("itme", item_id=item_id + 1))}


@app.get("/pairs/{left}/{right}")
async def read_pair(request: Request, left: str, right: str) -> dict[str, str]:
    return {"self": str(request.url_for("read_pair", left=left))}
