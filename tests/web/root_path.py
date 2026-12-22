from fastapi import FastAPI, Request

app = FastAPI(title="Rooted", root_path="/api")


@app.get("/")
async def index() -> dict[str, str]:
    return {"hello": "world"}


@app.get("/items/{item_id}")
async def item(item_id: int, request: Request) -> dict[str, str]:
    return {"id": str(item_id), "path": request.url.path}
