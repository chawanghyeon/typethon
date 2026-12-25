import asyncio
import functools
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass
from typing import Any, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")
SEEN: list[str] = []


async def retry(f: Callable[[], Awaitable[T]], n: int) -> T:
    for attempt in range(n):
        try:
            return await f()
        except ConnectionError as e:
            print("attempt", attempt, e)
    raise TimeoutError("gave up")


async def fetch(name: str, times: int = 2) -> str:
    await asyncio.sleep(0)
    return name * times


async def refuse() -> int:
    await asyncio.sleep(0)
    raise ConnectionError("refused")


async def note(text: str) -> None:
    global SEEN
    await asyncio.sleep(0)
    SEEN.append(text)


async def quiet(text: str) -> None:
    print("quiet", text)


async def slow() -> int:
    try:
        await asyncio.sleep(5)
    finally:
        print("slow left")
    return 1


async def longest(words: list[str]) -> list[str]:
    size = max(len(w) for w in words)
    await asyncio.sleep(0)
    return [w for w in words if len(w) == size]


async def grow(words: inout[list[str]]) -> int:
    await asyncio.sleep(0)
    words.append("grown")
    return len(words)


@dataclass
class Page:
    title: str
    words: list[str]


async def load(title: str) -> Page:
    await asyncio.sleep(0)
    return Page(title, [title, title + "!"])


async def page_of(make: Callable[[str], Coroutine[Any, Any, Page]], title: str) -> Page:
    return await make(title)


class Client:
    def __init__(self, base: str) -> None:
        self.base: str = base
        self.names: list[str] = ["n1", "n2"]

    async def post(self) -> str:
        await asyncio.sleep(0)
        return self.base + ",".join(self.names)

    async def limited(self, request: Callable[[], Awaitable[str]]) -> str:
        first = await request()
        return first + "|" + await request()

    async def send(self) -> str:
        return await self.limited(self.post)


class Hooks:
    def __init__(self, first: own[Callable[[str], Awaitable[None]]]) -> None:
        self.first: Callable[[str], Awaitable[None]] = first
        self.later: list[Callable[[str], Awaitable[None]]] = []
        self.named: dict[str, Callable[[str], Awaitable[None]]] = {"note": note, "quiet": quiet}

    def add(self: inout[Self], hook: own[Callable[[str], Awaitable[None]]]) -> None:
        self.later.append(hook)

    async def run(self, text: str) -> None:
        await self.first(text)
        for hook in self.later:
            await hook(text)
        await self.named["quiet"](text + "?")


async def both(f: own[Callable[[str], Awaitable[str]]], g: own[Callable[[], Awaitable[int]]]) -> None:
    left, right = await asyncio.gather(f("ab"), f("x"))
    print(left, right, await g())
    task = asyncio.create_task(f("cd"))  # type: ignore
    print(await task)


async def changed(f: Callable[[inout[list[str]]], Awaitable[int]]) -> None:
    words = ["one"]
    print(await f(words), words)


async def picked(f: Callable[[list[str]], Awaitable[list[str]]]) -> None:
    words = ["a", "bbb", "ccc"]
    print(await f(words), len(words))


def prefixed(prefix: str, names: own[list[str]]) -> Callable[[str], Awaitable[str]]:
    async def add(text: str) -> str:
        await asyncio.sleep(0)
        return prefix + text + "/" + "+".join(names)

    return add


async def nested() -> None:
    counts = [0]
    words = ["x", "y"]

    async def third_time() -> str:
        counts[0] += 1
        await asyncio.sleep(0)
        if counts[0] < 3:
            raise ConnectionError(f"try {counts[0]}")
        return " ".join(words)

    print(await retry(third_time, 5), counts, words)


async def stopped() -> None:
    try:
        await retry(refuse, 2)
    except TimeoutError as e:
        print("stopped", e)

    async def wait_for(f: Callable[[], Awaitable[int]]) -> int:
        return await asyncio.wait_for(f(), 0.01)

    try:
        print(await wait_for(slow))
    except TimeoutError:
        print("too slow")


async def cancelled(f: own[Callable[[], Awaitable[int]]]) -> None:
    task = asyncio.create_task(f())  # type: ignore
    await asyncio.sleep(0)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("cancelled")


async def count() -> int:
    await asyncio.sleep(0)
    return 7


async def main() -> None:
    print(await retry(count, 2))
    print(await retry(lambda: fetch("ab", 3), 2))
    request = functools.partial(fetch, "p", times=4)
    print(await retry(request, 1))
    page = await page_of(load, "home")
    print(page.title, page.words)
    print(await Client("base:").send())
    hooks = Hooks(note)
    hooks.add(quiet)
    await hooks.run("hook")
    print(SEEN)
    await both(fetch, count)
    await both(prefixed(">", ["m", "n"]), count)
    await changed(grow)
    await picked(longest)
    await nested()
    await stopped()
    await cancelled(slow)
    local: Callable[[str], Awaitable[str]] = fetch
    print(await local("z"))


if __name__ == "__main__":
    asyncio.run(main())
