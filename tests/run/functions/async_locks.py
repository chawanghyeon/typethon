import asyncio


async def worker(lock: asyncio.Lock, name: str, rounds: int) -> None:
    for i in range(rounds):
        async with lock:
            print(name, "holds", i)
            await asyncio.sleep(0)
            print(name, "lets go", i)


async def waiter(event: asyncio.Event, name: str) -> None:
    print(name, "waits")
    await event.wait()
    print(name, "released")


async def grab(lock: asyncio.Lock, name: str) -> None:
    print(name, "asks")
    async with lock:
        print(name, "got it")


async def main() -> None:
    lock = asyncio.Lock()
    await asyncio.gather(worker(lock, "a", 2), worker(lock, "b", 2), worker(lock, "c", 1))
    print(lock.locked())
    event = asyncio.Event()
    first = asyncio.create_task(waiter(event, "w1"))
    second = asyncio.create_task(waiter(event, "w2"))
    await asyncio.sleep(0)
    print(event.is_set())
    event.set()
    print(event.is_set())
    await first
    await second
    event.clear()
    print(event.is_set())
    held = await lock.acquire()
    print(held, lock.locked())
    task = asyncio.create_task(grab(lock, "x"))
    await asyncio.sleep(0)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("cancelled while it waited")
    lock.release()
    print(lock.locked())
    try:
        lock.release()
    except RuntimeError as e:
        print("release", e)
    await grab(lock, "y")


if __name__ == "__main__":
    asyncio.run(main())
