import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from typethon import inout, own

T = TypeVar("T")


async def retry(f: Callable[[], Awaitable[T]], times: int) -> T:
    for attempt in range(times):
        try:
            return await f()
        except ConnectionError as e:
            print("again", attempt, e)
    raise TimeoutError("gave up")


async def fetch(name: str) -> str:
    await asyncio.sleep(0)
    return name.upper()


async def flaky(names: list[str]) -> int:
    await asyncio.sleep(0)
    if len(names) < 3:
        raise ConnectionError(f"only {len(names)}")
    return len(names)


def named(prefix: str) -> Callable[[str], Awaitable[str]]:
    parts = [prefix, prefix + "-"]

    async def call(text: str) -> str:
        await asyncio.sleep(0)
        return parts[1] + text + str(len(parts))

    return call


class Table:
    def __init__(self) -> None:
        self.all: dict[str, Callable[[str], Awaitable[str]]] = {}

    def add(self: inout["Table"], name: str, f: own[Callable[[str], Awaitable[str]]]) -> None:
        self.all[name] = f

    async def run(self, name: str, text: str) -> str:
        return await self.all[name](text)


async def both(f: own[Callable[[str], Awaitable[str]]]) -> None:
    first = asyncio.create_task(f("one"))
    second = asyncio.create_task(f("two"))
    print(await first, await second)
    print(await asyncio.gather(f("three"), f("four")))


async def optional(f: Callable[[], Awaitable[int | None]]) -> None:
    print(await f())


async def seven() -> int:
    return 7


async def stop(f: own[Callable[[], Awaitable[int]]]) -> None:
    try:
        await asyncio.wait_for(f(), 0.001)
    except TimeoutError:
        print("stopped")


async def main() -> None:
    print(await retry(lambda: fetch("ab"), 3))
    names = ["a"]

    async def more() -> int:
        names.append("x")
        return await flaky(names)

    print(await retry(more, 4), names)
    table = Table()
    table.add("n", named("n"))
    table.add("f", fetch)
    print(await table.run("n", "x"), await table.run("f", "x"))
    await both(named("b"))
    await both(fetch)
    await optional(seven)

    async def long() -> int:
        try:
            await asyncio.sleep(5)
        finally:
            print("left", names)
        return 1

    await stop(long)


if __name__ == "__main__":
    asyncio.run(main())
