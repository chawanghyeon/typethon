import asyncio


async def work(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def shielded() -> None:
    task = asyncio.create_task(work(1))
    print(await asyncio.shield(task))


async def in_order() -> None:
    task = asyncio.create_task(work(2))
    print(len(asyncio.as_completed([task])))


async def main() -> None:
    await shielded()
    await in_order()


if __name__ == "__main__":
    asyncio.run(main())
