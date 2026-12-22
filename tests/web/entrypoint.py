import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


@app.get("/items/{item_id}")
def read_item(item_id: int, q: str | None = None) -> dict[str, str]:
    return {"item_id": str(item_id), "q": q or "none"}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8123)
