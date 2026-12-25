import asyncio
from collections.abc import Awaitable, Callable


def next_number() -> int:
    print("counted")
    return 1


async def double(n: int) -> int:
    return n * 2


async def call(f: Callable[[], Awaitable[int]]) -> int:
    return await f()


async def main() -> None:
    print(await call(lambda: double(next_number())))
    print(await call(lambda: 3))


if __name__ == "__main__":
    asyncio.run(main())
