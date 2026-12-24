import asyncio


async def work(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def main() -> None:
    a = asyncio.create_task(work(1))
    b = asyncio.create_task(work(2))
    print(await (a if a.done() else b))


if __name__ == "__main__":
    asyncio.run(main())
