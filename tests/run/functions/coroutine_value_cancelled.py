import asyncio
from collections.abc import Awaitable, Callable
from typing import Self

from typethon import inout, own


class Bot:
    def __init__(self) -> None:
        self.hooks: dict[str, Callable[[str], Awaitable[int]]] = {}

    def on(self: inout[Self], name: str, hook: own[Callable[[str], Awaitable[int]]]) -> None:
        self.hooks[name] = hook


async def slow(text: str) -> int:
    parts = [text, text + "!"]
    try:
        await asyncio.sleep(5)
    finally:
        print("left", parts)
    return len(parts)


async def fails(text: str) -> int:
    await asyncio.sleep(0)
    raise ValueError(text)


async def retry(f: Callable[[], Awaitable[int]], times: int) -> int:
    for k in range(times):
        try:
            return await f()
        except ValueError as err:
            print("again", k, err)
    return -1


async def start(f: own[Callable[[str], Awaitable[int]]]) -> None:
    task = asyncio.create_task(f("bye"))  # type: ignore
    await asyncio.sleep(0.01)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("cancelled")


async def main() -> None:
    hooks: dict[str, Callable[[str], Awaitable[int]]] = {"a": fails}
    hooks["b"] = slow
    try:
        await asyncio.wait_for(hooks["b"]("x"), 0.01)
    except TimeoutError:
        print("timeout")
    word = "w" * 3

    async def again() -> int:
        return await hooks["a"](word)

    print(await retry(again, 2))
    await start(slow)
    left = asyncio.create_task(slow("left at exit"))
    await asyncio.sleep(0)
    print(left.done())


if __name__ == "__main__":
    asyncio.run(main())
