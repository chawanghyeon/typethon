import asyncio
from collections.abc import AsyncIterator


async def count(n: int) -> AsyncIterator[int]:
    for i in range(n):
        yield i


async def main() -> None:
    items = [count(2), count(3)]
    print(len(items))


if __name__ == "__main__":
    asyncio.run(main())
