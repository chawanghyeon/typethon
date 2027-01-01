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

    def close(self: inout[Self]) -> None:
        self.closing = True


two = Pool("two")
inside = Pool("inside")
passed = Pool("passed")
looped = Pool("none")
results: list[int] = []


def start(key: int) -> None:
    global inside
    inside.runs[key] = asyncio.create_task(inside.one(key))


async def fill(count: int) -> int:
    global inside
    workers = [asyncio.create_task(inside.work(1)) for _ in range(2)]
    for i in range(count):
        await inside.queue.put(i)
    await inside.queue.join()
    for worker in workers:
        worker.cancel()
    return len(inside.done)


async def two_tasks() -> None:
    global two
    first = asyncio.create_task(two.one(1))
    second = asyncio.create_task(two.one(2))
    await first
    await second
    print(two.name, two.done, two.closing)


async def from_inside() -> None:
    global inside
    print(await fill(5))
    start(7)
    start(8)
    print(sorted(inside.runs))
    while inside.runs:
        await asyncio.sleep(0)
    inside.close()
    print(sorted(inside.done), inside.closing)


async def through_a_function() -> None:
    global passed
    task = asyncio.create_task(passed.one(3))
    await task
    passed.done.append(4)
    print(passed.done)


async def add(found: inout[list[int]], n: int) -> None:
    await asyncio.sleep(0)
    found.append(n)


async def made_in_a_try(fail: bool) -> None:
    global results
    try:
        results.clear()
        if fail:
            raise ValueError("failed")
        await asyncio.gather(add(results, 1), add(results, 2))
    except ValueError as e:
        print(e)
        return
    print(results)


async def made_in_a_loop() -> None:
    global looped
    for i in range(3):
        looped.name = f"loop{i}"
        looped.done.clear()
        await asyncio.gather(looped.one(i), looped.one(i + 10))
        print(looped.name, looped.done)


async def main() -> None:
    await two_tasks()
    await from_inside()
    await through_a_function()
    await made_in_a_try(False)
    await made_in_a_try(True)
    await made_in_a_loop()


if __name__ == "__main__":
    asyncio.run(main())
