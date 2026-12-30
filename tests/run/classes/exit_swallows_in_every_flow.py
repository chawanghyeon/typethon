from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from typing import Self

from typethon import inout, own


class Failed(Exception):
    def __init__(self, code: int, text: str) -> None:
        super().__init__(f"{code}: {text}")
        self.code: int = code


class Guard:
    def __init__(self, name: str, codes: own[set[int]]) -> None:
        self.name: str = name
        self.codes: set[int] = codes
        self.seen: list[str] = []

    def __enter__(self) -> Self:
        print("enter", self.name)
        return self

    def __exit__(self: inout[Self], kind: type[BaseException] | None, exc: BaseException | None, tb: object) -> bool:
        if exc is None:
            print("clean", self.name)
            return False
        self.seen.append(str(exc))
        print("exit", self.name, repr(exc))
        return isinstance(exc, Failed) and exc.code in self.codes


class AsyncGuard:
    def __init__(self, swallow: bool) -> None:
        self.swallow: bool = swallow
        self.count: int = 0

    async def __aenter__(self) -> Self:
        await asyncio.sleep(0)
        return self

    async def __aexit__(
        self: inout[Self], kind: type[BaseException] | None, exc: BaseException | None, tb: object
    ) -> bool | None:
        await asyncio.sleep(0)
        if exc is not None:
            self.count += 1
            print("async", type(exc).__name__, exc)
            return self.swallow
        return None


def looped(guard: inout[Guard]) -> list[int]:
    done: list[int] = []
    for i in range(6):
        with guard:
            if i == 1:
                continue
            if i == 4:
                break
            if i % 2 == 0:
                raise Failed(i, "even")
            done.append(i)
    return done


def returned(n: int) -> int:
    with Guard("ret", {1}):
        if n == 1:
            raise Failed(1, "one")
        return n * 10
    return -1


def nested() -> str:
    text = "start"
    with Guard("outer", {7}) as outer:
        with Guard("inner", {8}):
            text = "in"
            raise Failed(7, "seven")
        text = "never"
    return text + str(outer.seen)


@contextmanager
def around(name: str) -> Generator[Guard]:
    print("open", name)
    try:
        with Guard(name, {3}) as g:
            yield g
            print("after yield")
    finally:
        print("close", name)
    print("end", name)


@asynccontextmanager
async def spaced(swallow: bool) -> AsyncGenerator[int]:
    async with AsyncGuard(swallow):
        yield 5
    print("spaced done")


async def run() -> None:
    async with spaced(True) as n:
        print(n)
        raise ValueError("lost")
    try:
        async with spaced(False) as n:
            raise KeyError("kept")
    except KeyError as e:
        print("got", e)
    g = AsyncGuard(True)
    for i in range(3):
        async with g:
            await asyncio.sleep(0)
            if i:
                raise RuntimeError(str(i))
    print(g.count)


def main() -> None:
    g = Guard("loop", {0, 2})
    print(looped(g), g.seen)
    print(returned(1), returned(2))
    print(nested())
    with around("a") as a:
        print(a.name)
        raise Failed(3, "three")
    try:
        with around("b"):
            raise Failed(4, "four")
    except Failed as e:
        print("out", e.code)
    asyncio.run(run())


if __name__ == "__main__":
    main()
