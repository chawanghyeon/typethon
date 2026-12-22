import asyncio


async def count(n: int) -> int:
    for i in range(n):
        await asyncio.sleep(0)
        yield i


async def main() -> None:
    print(await count(3))


if __name__ == "__main__":
    asyncio.run(main())
