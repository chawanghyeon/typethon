import asyncio
from typing import Self

from typethon import inout


async def work(n: int) -> int:
    await asyncio.sleep(0)
    if n < 0:
        raise ValueError(f"negative {n}")
    return n * 2


async def forever() -> None:
    while True:
        await asyncio.sleep(0.01)


class Job:
    def __init__(self, name: str, n: int) -> None:
        self.name: str = name
        self.run: asyncio.Task[int] = asyncio.create_task(work(n))

    async def result(self) -> int:
        return await self.run

    def stop(self) -> bool:
        return self.run.cancel()


class Poller:
    def __init__(self) -> None:
        self.loop: asyncio.Task[None] | None = None

    def start(self: inout[Self]) -> None:
        if self.loop is None:
            self.loop = asyncio.create_task(forever())

    async def stop(self: inout[Self]) -> str:
        if self.loop is None:
            return "idle"
        self.loop.cancel()
        try:
            await self.loop
        except asyncio.CancelledError:
            self.loop = None
            return "stopped"
        return "ended"


async def main() -> None:
    job = Job("a", 4)
    print(job.run.done())
    print(await job.run, job.run.done(), await job.result())
    failing = Job("b", -1)
    try:
        await failing.run
    except ValueError as e:
        print(failing.name, e, failing.run.done())
    late = Job("c", 1)
    print(late.stop(), late.run.cancelled())
    try:
        await late.run
    except asyncio.CancelledError:
        print(late.name, late.run.cancelled(), late.stop())
    last = Job("d", 5)
    print(await asyncio.wait_for(last.run, 1))
    poller = Poller()
    print(await poller.stop())
    poller.start()
    await asyncio.sleep(0.02)
    print(await poller.stop())
    print(poller.loop is None)


if __name__ == "__main__":
    asyncio.run(main())
