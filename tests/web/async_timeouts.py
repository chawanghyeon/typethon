import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

RUNNING: list[asyncio.Task[None]] = []


async def background() -> None:
    await asyncio.sleep(0)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        async with asyncio.timeout(0.02):
            await asyncio.sleep(5)
    except TimeoutError:
        print("startup went on")
    yield


app = FastAPI(lifespan=lifespan)


async def part(n: int) -> int:
    await asyncio.sleep(5)
    return n


@app.get("/slow")
async def slow() -> dict[str, str]:
    try:
        async with asyncio.timeout(0.05):
            await asyncio.sleep(5)
    except TimeoutError:
        return {"state": "timeout"}
    return {"state": "done"}


@app.get("/quick")
async def quick() -> dict[str, str]:
    async with asyncio.timeout(5):
        await asyncio.sleep(0)
    return {"state": "done"}


@app.get("/parts")
async def parts() -> dict[str, str]:
    try:
        async with asyncio.timeout(0.05):
            await asyncio.gather(part(1), part(2))
    except TimeoutError:
        return {"state": "timeout"}
    return {"state": "done"}


@app.get("/kept")
async def kept() -> dict[str, int]:
    global RUNNING
    RUNNING.append(asyncio.create_task(background()))
    return {"running": len(RUNNING)}
