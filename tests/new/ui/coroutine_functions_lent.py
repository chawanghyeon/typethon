import asyncio
from collections.abc import Awaitable, Callable


async def one() -> int:
    return 1


async def outer(f: Callable[[], Awaitable[int]]) -> int:
    async def inner() -> int:
        return await f()

    task = asyncio.create_task(inner())
    return await task


async def many(f: Callable[[], Awaitable[int]]) -> list[int]:
    return await asyncio.gather(*[f() for _ in range(3)])


def lazy(f: Callable[[], Awaitable[int]]) -> Callable[[], Awaitable[int]]:
    return lambda: f()


async def size(words: list[str]) -> int:
    return len(words)


async def sizes(words: list[str]) -> list[int]:
    return await asyncio.gather(*[size(words) for _ in range(2)])


async def main() -> None:
    print(await outer(one), await many(one), await lazy(one)())


if __name__ == "__main__":
    asyncio.run(main())
