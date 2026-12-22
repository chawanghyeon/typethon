import asyncio


async def producer(queue: asyncio.Queue[str], n: int) -> None:
    for i in range(n):
        await queue.put(f"job {i}")
        await asyncio.sleep(0.001)


async def consumer(name: str, queue: asyncio.Queue[str], done: asyncio.Queue[str]) -> None:
    while True:
        job = await queue.get()
        await asyncio.sleep(0.002)
        await done.put(f"{name}: {job}")
        queue.task_done()


async def main() -> None:
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=2)
    done: asyncio.Queue[str] = asyncio.Queue()
    workers = [asyncio.create_task(consumer(f"w{i}", queue, done)) for i in range(3)]
    await producer(queue, 7)
    await queue.join()
    for w in workers:
        w.cancel()
    seen: list[str] = []
    while not done.empty():
        seen.append(done.get_nowait().split(": ")[1])
    print(sorted(seen))
    try:
        async with asyncio.timeout(0.01):
            await queue.get()
    except TimeoutError:
        print("timed out", queue.qsize())


if __name__ == "__main__":
    asyncio.run(main())
