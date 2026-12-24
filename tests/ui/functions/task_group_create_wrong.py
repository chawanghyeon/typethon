import asyncio

from typethon import inout


async def work(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def add(items: inout[list[int]], n: int) -> None:
    await asyncio.sleep(0)
    items.append(n)


async def main() -> None:
    items: list[int] = []
    async with asyncio.TaskGroup() as tg:
        tg.create_task(work(1), name="first")
        tg.create_task(work)
        tg.create_task(add(items, 2))
    print(items)


if __name__ == "__main__":
    asyncio.run(main())
