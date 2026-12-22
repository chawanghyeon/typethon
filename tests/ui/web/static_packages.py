from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

app = FastAPI()
app.mount("/static", StaticFiles(packages=["pkg"]), name="static")


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
