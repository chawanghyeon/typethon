import asyncio

from typethon import inout


class Stats:
    def __init__(self) -> None:
        self.done: int = 0
        self.names: list[str] = []


async def worker(q: asyncio.Queue[int], out: inout[list[int]]) -> None:
    while True:
        n = await q.get()
        out.append(n * 2)
        q.task_done()


async def work(name: str, stats: inout[Stats], seen: inout[dict[str, int]]) -> None:
    for i in range(3):
        await asyncio.sleep(0)
        stats.done += 1
        seen[name] = seen.get(name, 0) + i
    stats.names.append(name)


DOUBLED: list[int] = []
STATS = Stats()
SEEN: dict[str, int] = {}
TOTALS: list[int] = []


async def queue_and_list() -> None:
    global DOUBLED
    q: asyncio.Queue[int] = asyncio.Queue()
    DOUBLED.clear()
    task = asyncio.create_task(worker(q, DOUBLED))
    for i in range(5):
        await q.put(i)
    await q.join()
    task.cancel()
    print(DOUBLED)


async def object_and_dict() -> None:
    global STATS, SEEN
    await asyncio.gather(work("a", STATS, SEEN), work("b", STATS, SEEN))
    print(STATS.done, sorted(STATS.names), sorted(SEEN.items()))


async def shared_by_a_loop() -> None:
    global TOTALS
    tasks = [asyncio.create_task(add(TOTALS, i)) for i in range(4)]
    for t in tasks:
        await t
    print(TOTALS)


async def add(totals: inout[list[int]], i: int) -> None:
    for _ in range(4 - i):
        await asyncio.sleep(0)
    totals.append(i)


async def main() -> None:
    await queue_and_list()
    await object_and_dict()
    await shared_by_a_loop()
    await queue_and_list()


if __name__ == "__main__":
    asyncio.run(main())
