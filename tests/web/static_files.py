from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

app = FastAPI()


@app.get("/api")
async def api() -> dict[str, str]:
    return {"api": "ok"}


app.mount("/static", StaticFiles(directory="tests/web/data"), name="static")
app.mount("/site", StaticFiles(directory="tests/web/data/site", html=True), name="site")
