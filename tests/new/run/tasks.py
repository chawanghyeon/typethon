import asyncio


async def add(a: int, b: int) -> int:
    await asyncio.sleep(0)
    return a + b


async def main() -> None:
    print(await add(1, 2))
    await asyncio.sleep(0.01)
    print("slept")


if __name__ == "__main__":
    asyncio.run(main())
