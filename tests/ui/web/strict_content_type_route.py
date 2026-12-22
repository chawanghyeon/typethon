from fastapi import FastAPI

app = FastAPI()


@app.post("/items/", strict_content_type=False)
async def create_item(name: str) -> str:
    return name
