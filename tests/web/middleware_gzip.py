from collections.abc import Iterator

from fastapi import FastAPI, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import PlainTextResponse, StreamingResponse

app = FastAPI()
app.add_middleware(GZipMiddleware, minimum_size=300)


def lines(count: int) -> str:
    return "".join([f"line {i} of the quick brown fox\n" for i in range(count)])


def block(count: int) -> Iterator[str]:
    if count > 0:
        yield lines(count)


@app.get("/big")
async def big() -> dict[str, list[str]]:
    return {"items": [f"item {i}" for i in range(60)]}


@app.get("/small")
async def small() -> dict[str, bool]:
    return {"ok": True}


@app.get("/text")
async def text() -> PlainTextResponse:
    return PlainTextResponse(lines(30))


@app.get("/stream/{count}")
async def stream(count: int) -> StreamingResponse:
    return StreamingResponse(block(count), media_type="text/plain")


@app.get("/event")
async def event() -> Response:
    return Response(lines(30), media_type="text/event-stream")


@app.get("/image")
async def image() -> Response:
    return Response(b"".join([b"\x89PNG data" for _ in range(60)]), media_type="image/png")


@app.get("/encoded")
async def encoded() -> Response:
    return Response(lines(30), media_type="text/plain", headers={"content-encoding": "identity"})


@app.get("/varied")
async def varied() -> Response:
    return Response(lines(30), media_type="text/plain", headers={"vary": "Origin"})
