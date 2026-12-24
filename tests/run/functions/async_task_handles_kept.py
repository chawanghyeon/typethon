import asyncio

from typethon import own

running: list[asyncio.Task[None]] = []


async def work() -> None:
    await asyncio.sleep(0)


async def one(n: int) -> str:
    return f"one {n}"


async def starter() -> asyncio.Task[str]:
    return asyncio.create_task(one(1))


async def keep(task: own[asyncio.Task[str]]) -> asyncio.Task[str]:
    return task


async def main() -> None:
    global running
    running.append(asyncio.create_task(work()))
    asyncio.create_task(starter())  # noqa: RUF006
    await asyncio.sleep(0.01)
    print("done", running[0].done())
    for n in range(80):
        task = asyncio.create_task(one(n))
        asyncio.create_task(keep(task))  # noqa: RUF006
        await asyncio.sleep(0)
    print("kept")


if __name__ == "__main__":
    asyncio.run(main())
