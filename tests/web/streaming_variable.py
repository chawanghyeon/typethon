import asyncio
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()


async def letters(count: int, prefix: str) -> AsyncIterator[str]:
    for i in range(count):
        await asyncio.sleep(0)
        yield f"{prefix}{i};"


def lines(count: int) -> list[str]:
    return [f"line {i}\n" for i in range(count)]


def feed(count: int, prefix: str) -> StreamingResponse:
    return StreamingResponse(letters(count, prefix), media_type="text/plain", headers={"x-helper": "yes"})


@app.get("/held/{count}")
async def held(count: int) -> StreamingResponse:
    response = StreamingResponse(letters(count, "h"), media_type="text/plain")
    response.headers["x-held"] = "1"
    response.set_cookie("seen", "yes")
    if count > 2:
        response.status_code = 202
    return response


@app.get("/choice/{count}")
async def choice(count: int, plain: bool = False) -> StreamingResponse:
    return (
        StreamingResponse(letters(count, "p"), media_type="text/plain")
        if plain
        else StreamingResponse(lines(count), media_type="text/csv")
    )


@app.get("/helper/{count}")
async def helper(count: int) -> StreamingResponse:
    return feed(count, "f")


@app.get("/guarded/{count}")
async def guarded(count: int, short: bool = False) -> StreamingResponse:
    if short:
        return StreamingResponse(letters(1, "s"), media_type="text/plain")
    if count > 5:
        return StreamingResponse(letters(5, "m"), media_type="text/plain")
    return StreamingResponse(letters(count, "g"), media_type="text/plain")
