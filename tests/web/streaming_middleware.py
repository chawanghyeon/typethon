import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"])


@app.middleware("http")
async def guarded(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if "x-deny" in request.headers:
        return Response("denied", status_code=403)
    return await call_next(request)


@app.middleware("http")
async def tagged(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    response.headers["x-tagged"] = "yes"
    return response


async def numbers(limit: int) -> AsyncIterator[str]:
    for n in range(limit):
        await asyncio.sleep(0)
        yield f"data: {n}\n\n"


@app.get("/events/{count}")
async def events(count: int) -> StreamingResponse:
    return StreamingResponse(numbers(count), media_type="text/event-stream")


@app.get("/early/{count}")
async def early(count: int) -> StreamingResponse:
    if count > 3:
        raise HTTPException(status_code=400, detail="too many")
    return StreamingResponse(numbers(count), media_type="text/event-stream", headers={"x-own": "route"})


@app.get("/sized")
async def sized() -> StreamingResponse:
    return StreamingResponse(numbers(2), media_type="text/plain", headers={"content-length": "18"})
