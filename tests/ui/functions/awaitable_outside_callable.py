import asyncio
from collections.abc import Awaitable


async def one() -> int:
    return 1


async def total(jobs: list[Awaitable[int]]) -> int:
    return len(jobs)


async def main() -> None:
    print(await one())


if __name__ == "__main__":
    asyncio.run(main())
