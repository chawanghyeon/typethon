import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

RESULTS: list[str] = []


async def worker(queue: asyncio.Queue[str]) -> None:
    global RESULTS
    while True:
        item = await queue.get()
        await asyncio.sleep(0)
        RESULTS.append(item.upper())
        queue.task_done()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.queue: asyncio.Queue[str] = asyncio.Queue()
    task = asyncio.create_task(worker(app.state.queue))
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("worker stopped")


app = FastAPI(lifespan=lifespan)


@app.post("/jobs/{name}")
async def submit(name: str, request: Request) -> dict[str, str]:
    await request.app.state.queue.put(name)
    return {"accepted": name}


@app.get("/results")
async def results(request: Request) -> list[str]:
    await request.app.state.queue.join()
    return RESULTS


@app.get("/stats")
async def stats(request: Request) -> dict[str, int]:
    return {"processed": len(RESULTS), "pending": request.app.state.queue.qsize()}
