import asyncio
from collections.abc import Awaitable, Callable


async def one() -> int:
    return 1


def start(f: Callable[[], Awaitable[int]]) -> int:
    return asyncio.run(f())


if __name__ == "__main__":
    print(start(one))
