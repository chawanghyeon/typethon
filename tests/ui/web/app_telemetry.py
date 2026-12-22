from fastapi import FastAPI

app = FastAPI(telemetry=True)


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}
