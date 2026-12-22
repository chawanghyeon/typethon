import asyncio
from collections.abc import AsyncIterator


async def drain(items: list[int]) -> AsyncIterator[int]:
    try:
        for item in items:
            await asyncio.sleep(0)
            yield item
    finally:
        print("cleanup")


async def main() -> None:
    async for x in drain([1, 2, 3]):
        print(x)


if __name__ == "__main__":
    asyncio.run(main())
