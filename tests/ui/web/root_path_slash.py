from fastapi import FastAPI

app = FastAPI(root_path="/api/")


@app.get("/")
async def read() -> dict[str, str]:
    return {"hello": "world"}
