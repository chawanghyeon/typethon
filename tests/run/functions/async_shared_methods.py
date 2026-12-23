import asyncio
from typing import Self

from typethon import inout


class Pool:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.queue: asyncio.Queue[int] = asyncio.Queue()
        self.lock: asyncio.Lock = asyncio.Lock()
        self.done: list[int] = []
        self.runs: dict[int, asyncio.Task[None]] = {}
        self.closing: bool = False

    async def work(self: inout[Self], number: int) -> None:
        while True:
            item = await self.queue.get()
            async with self.lock:
                await asyncio.sleep(0)
                self.done.append(item * number)
            self.queue.task_done()

    async def one(self: inout[Self], key: int) -> None:
        await asyncio.sleep(0)
        self.done.append(key)
        self.runs.pop(key, None)

    def start(self, key: int) -> None:
        self.runs[key] = asyncio.create_task(self.one(key))

    def close(self: inout[Self]) -> None:
        self.closing = True

    async def fill(self, count: int) -> int:
        workers = [asyncio.create_task(self.work(1)) for _ in range(2)]
        for i in range(count):
            await self.queue.put(i)
        await self.queue.join()
        for worker in workers:
            worker.cancel()
        return len(self.done)


async def two_tasks() -> None:
    pool = Pool("two")
    first = asyncio.create_task(pool.one(1))
    second = asyncio.create_task(pool.one(2))
    await first
    await second
    print(pool.name, pool.done, pool.closing)


async def from_inside() -> None:
    pool = Pool("inside")
    print(await pool.fill(5))
    pool.start(7)
    pool.start(8)
    print(sorted(pool.runs))
    while pool.runs:
        await asyncio.sleep(0)
    pool.close()
    print(sorted(pool.done), pool.closing)


async def run(pool: Pool) -> None:
    task = asyncio.create_task(pool.one(3))
    await task
    pool.done.append(4)


async def through_a_function() -> None:
    pool = Pool("passed")
    await run(pool)
    print(pool.done)


async def add(results: inout[list[int]], n: int) -> None:
    await asyncio.sleep(0)
    results.append(n)


async def made_in_a_try(fail: bool) -> None:
    try:
        results: list[int] = []
        if fail:
            raise ValueError("failed")
        await asyncio.gather(add(results, 1), add(results, 2))
    except ValueError as e:
        print(e)
        return
    print(results)


async def made_in_a_loop() -> None:
    for i in range(3):
        pool = Pool(f"loop{i}")
        await asyncio.gather(pool.one(i), pool.one(i + 10))
        print(pool.name, pool.done)


async def main() -> None:
    await two_tasks()
    await from_inside()
    await through_a_function()
    await made_in_a_try(False)
    await made_in_a_try(True)
    await made_in_a_loop()


if __name__ == "__main__":
    asyncio.run(main())
