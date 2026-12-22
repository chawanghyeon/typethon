import asyncio
from collections.abc import AsyncIterator


async def count(n: int) -> AsyncIterator[int]:
    for i in range(n):
        await asyncio.sleep(0)
        yield i


async def main() -> None:
    for i in count(3):
        print(i)


if __name__ == "__main__":
    asyncio.run(main())
