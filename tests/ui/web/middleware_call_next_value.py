from fastapi import FastAPI, Request, Response

app = FastAPI()


@app.middleware("http")
async def keep(request: Request, call_next) -> Response:
    later = call_next
    return await later(request)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
