import asyncio


async def number() -> int:
    await asyncio.sleep(0)
    return 1


async def text() -> str:
    await asyncio.sleep(0)
    return "a"


async def main() -> None:
    print(await asyncio.gather(number(), text()))


if __name__ == "__main__":
    asyncio.run(main())
