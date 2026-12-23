import asyncio


async def work() -> int:
    return 1


async def main() -> None:
    print(await asyncio.wait_for(work(), 1.0, 2.0))


if __name__ == "__main__":
    asyncio.run(main())
