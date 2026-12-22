from fastapi import FastAPI, Request, Response

app = FastAPI()


@app.middleware("websocket")
async def keep(request: Request, call_next) -> Response:
    return await call_next(request)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
