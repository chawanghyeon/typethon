import asyncio

QUEUE: asyncio.Queue[int] = asyncio.Queue(2)
LOCK = asyncio.Lock()
DONE = asyncio.Event()
SLOTS = asyncio.Semaphore(2)


async def make() -> None:
    for i in range(5):
        await QUEUE.put(i)
        print("put", i)
    await QUEUE.join()
    DONE.set()


async def take() -> None:
    while True:
        item = await QUEUE.get()
        print("got", item)
        QUEUE.task_done()


async def one(name: str) -> None:
    async with LOCK:
        print(name, "locked")
        await asyncio.sleep(0)
    async with SLOTS:
        print(name, "slot")
        await asyncio.sleep(0.001)


async def bad() -> None:
    await asyncio.sleep(0)
    raise ValueError("bad")


async def main() -> None:
    maker = asyncio.create_task(make())
    taker = asyncio.create_task(take())
    await DONE.wait()
    taker.cancel()
    await maker
    await asyncio.gather(one("a"), one("b"), one("c"))
    async with asyncio.TaskGroup() as group:
        first = group.create_task(one("d"))
        group.create_task(one("e"))
    print(first.done())
    try:
        async with asyncio.timeout(0.01):
            await asyncio.sleep(3)
    except TimeoutError:
        print("too long")
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(bad())
            group.create_task(one("f"))
            await asyncio.sleep(1)
    except ExceptionGroup as errors:
        print(errors, len(errors.exceptions))


if __name__ == "__main__":
    asyncio.run(main())
