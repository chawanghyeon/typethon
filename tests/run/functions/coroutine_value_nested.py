import asyncio
from collections.abc import Awaitable, Callable

from typethon import own


async def number() -> int:
    await asyncio.sleep(0)
    return 4


async def twice(f: Callable[[], Awaitable[int]]) -> int:
    return await f() + await f()


async def shown(f: Callable[[], Awaitable[int]]) -> None:
    print(await f())


async def say(text: str) -> int:
    await asyncio.sleep(0)
    return len(text)


def waiting(names: own[list[str]]) -> Callable[[], Awaitable[int]]:
    async def wait() -> int:
        await asyncio.sleep(60)
        return len(names)

    return wait


async def start(f: own[Callable[[], Awaitable[int]]]) -> None:
    task = asyncio.create_task(f())  # type: ignore
    await asyncio.sleep(0)
    print("left running", task.done())


async def main() -> None:
    await shown(lambda: twice(number))
    text = "abc"
    await shown(lambda: say(text))
    await start(waiting(["a", "b"]))


if __name__ == "__main__":
    asyncio.run(main())
