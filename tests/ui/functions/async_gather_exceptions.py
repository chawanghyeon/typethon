import asyncio


async def work(x: int) -> int:
    await asyncio.sleep(0)
    return x


async def main() -> None:
    results = await asyncio.gather(work(1), work(2), return_exceptions=True)
    print(results)


if __name__ == "__main__":
    asyncio.run(main())
