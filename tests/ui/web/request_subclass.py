from fastapi import FastAPI, Request
from fastapi.routing import APIRoute

app = FastAPI()


class GzipRequest(Request):
    pass


class GzipRoute(APIRoute):
    pass


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}
