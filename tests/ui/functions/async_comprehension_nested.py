import asyncio
from collections.abc import AsyncIterator


async def count(n: int) -> AsyncIterator[int]:
    for i in range(n):
        yield i


async def main() -> None:
    print(input() + str([x async for x in count(3)]))


if __name__ == "__main__":
    asyncio.run(main())
