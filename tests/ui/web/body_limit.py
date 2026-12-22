from fastapi import FastAPI

app = FastAPI(max_body_size=1024 * 1024)


@app.post("/items")
async def create_item(item: dict[str, str]) -> dict[str, str]:
    return item
