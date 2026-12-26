import asyncio
from asyncio import TaskGroup

from typethon import own


async def double(n: int) -> int:
    await asyncio.sleep(0.02 * n)
    print("double", n)
    return n * 2


async def double_after(gate: asyncio.Event, n: int) -> int:
    await gate.wait()
    return await double(n)


async def leaf(n: int) -> None:
    await asyncio.sleep(0)
    print("leaf", n)


async def branch(tg: own[asyncio.TaskGroup], n: int) -> None:
    print("branch", n)
    for i in range(n):
        tg.create_task(leaf(i))


async def forever() -> None:
    while True:
        await asyncio.sleep(0.01)


async def from_import() -> int:
    async with TaskGroup() as tg:
        only = tg.create_task(double(1))
    return await only


async def nested() -> None:
    gate = asyncio.Event()
    async with asyncio.TaskGroup() as outer:
        outer.create_task(double_after(gate, 3))
        async with asyncio.TaskGroup() as inner:
            inner.create_task(double(1))
        print("inner done")
        gate.set()
    print("outer done")


async def main() -> None:
    async with asyncio.TaskGroup() as tg:
        a = tg.create_task(double(2))
        b = tg.create_task(double(1))
        print("made", a.done(), b.done())
    print(a.done(), b.done(), await a, await b)
    async with asyncio.TaskGroup():
        pass
    print("empty")
    runs: list[asyncio.Task[int]] = []
    async with asyncio.TaskGroup() as many:
        gate = asyncio.Event()
        for n in range(2):
            runs.append(many.create_task(double(n)))
        runs.append(many.create_task(double_after(gate, 2)))
        print("inside", await runs[1])
        gate.set()
    total = 0
    for run in runs:
        total += await run
    print(total)
    async with asyncio.TaskGroup() as grows:
        grows.create_task(branch(grows, 2))
    print("grown")
    async with asyncio.TaskGroup() as stops:
        endless = stops.create_task(forever())
        await asyncio.sleep(0.02)
        print(endless.cancel())
    print("cancelled", endless.cancelled())
    print(await from_import())
    await nested()


if __name__ == "__main__":
    asyncio.run(main())
