import asyncio
from collections.abc import AsyncIterator
from typethon import inout
from contextlib import asynccontextmanager


async def count(n: int) -> AsyncIterator[int]:
    for i in range(n):
        await asyncio.sleep(0)
        yield i


class Room:
    def __init__(self, name: str) -> None:
        self.name: str = name

    async def __aenter__(self) -> "Room":
        await asyncio.sleep(0)
        print("in", self.name)
        return self

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        await asyncio.sleep(0)
        print("out", self.name)


@asynccontextmanager
async def opened(name: str) -> AsyncIterator[str]:
    await asyncio.sleep(0)
    print("open", name)
    try:
        yield name * 2
    finally:
        await asyncio.sleep(0)
        print("close", name)


class Three:
    def __init__(self) -> None:
        self.n: int = 0

    def __aiter__(self) -> "Three":
        return self

    async def __anext__(self: inout["Three"]) -> int:
        await asyncio.sleep(0)
        if self.n == 3:
            raise StopAsyncIteration
        self.n += 1
        return self.n


async def main() -> None:
    async for i in count(3):
        print(i)
    print([i * 2 async for i in count(4) if i % 2])
    async with Room("a") as room:
        print("inside", room.name)
    async with opened("x") as text:
        print(text)
    try:
        async with opened("y"):
            raise ValueError("oops")
    except ValueError as error:
        print("got", error)


if __name__ == "__main__":
    asyncio.run(main())
