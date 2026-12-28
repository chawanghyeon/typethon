import asyncio
from collections.abc import AsyncIterator


async def fails(turns: int) -> None:
    for _ in range(turns):
        await asyncio.sleep(0)
    raise ValueError("child")


async def numbers(turns: int) -> AsyncIterator[int]:
    async with asyncio.TaskGroup() as group:
        group.create_task(fails(turns))
        yield 1
        yield 2


async def waits() -> None:
    async for n in numbers(1):
        print("got", n)
        await asyncio.sleep(1)


async def leaves() -> None:
    async for n in numbers(0):
        print("got", n)
        break
    print("reader ends")


async def cancelled_reader() -> None:
    task = asyncio.create_task(waits())
    try:
        await task
    except asyncio.CancelledError:
        print("the group cancelled its reader")


async def ended_reader() -> None:
    task = asyncio.create_task(leaves())
    await task
    print("done", task.done())


async def run() -> None:
    for turn in range(3):
        await cancelled_reader()
        await ended_reader()
        names = [str(turn) * 90 for _ in range(4)]
        await asyncio.sleep(0.01)
        print("turn", turn, len(names))


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
