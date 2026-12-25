import asyncio
from collections.abc import Awaitable, Callable


async def size(words: list[str]) -> int:
    await asyncio.sleep(0)
    return len(words)


async def one() -> int:
    return 1


async def lent(f: Callable[[], Awaitable[int]]) -> int:
    task = asyncio.create_task(f())
    return await task


class Runner:
    def __init__(self) -> None:
        self.f: Callable[[list[str]], Awaitable[int]] = size

    async def run(self) -> int:
        words = ["a"]
        task = asyncio.create_task(self.f(words))
        return await task


async def main() -> None:
    print(await lent(one), await Runner().run())


if __name__ == "__main__":
    asyncio.run(main())
