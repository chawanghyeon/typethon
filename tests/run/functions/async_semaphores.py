import asyncio


async def job(sem: asyncio.Semaphore, name: str) -> None:
    async with sem:
        print(name, "starts")
        await asyncio.sleep(0.01)
        print(name, "ends")


async def main() -> None:
    sem = asyncio.Semaphore(2)
    await asyncio.gather(job(sem, "a"), job(sem, "b"), job(sem, "c"), job(sem, "d"))
    print(sem.locked())
    bounded = asyncio.BoundedSemaphore(1)
    got = await bounded.acquire()
    print(got, bounded.locked())
    bounded.release()
    try:
        bounded.release()
    except ValueError as e:
        print("too many", e)
    try:
        bad = asyncio.Semaphore(-1)
        print(bad.locked())
    except ValueError as e:
        print("negative", e)
    blocked = asyncio.Semaphore(0)
    task = asyncio.create_task(job(blocked, "z"))
    await asyncio.sleep(0)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("z cancelled")
    blocked.release()
    print(blocked.locked())


if __name__ == "__main__":
    asyncio.run(main())
