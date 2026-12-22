from fastapi import FastAPI

app = FastAPI()


@app.get("/api")
async def api() -> dict[str, str]:
    return {"api": "ok"}


app.frontend("/", directory="tests/web/data/site")
