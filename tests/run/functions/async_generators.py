import asyncio
from collections.abc import AsyncGenerator, AsyncIterator

from typethon import own


class Box:
    def __init__(self, label: str, size: int) -> None:
        self.label: str = label
        self.size: int = size


async def count(n: int) -> AsyncIterator[int]:
    for i in range(n):
        await asyncio.sleep(0)
        yield i


async def words(text: str) -> AsyncIterator[str]:
    for word in text.split():
        await asyncio.sleep(0)
        yield word.upper()


async def pairs(items: own[list[str]]) -> AsyncGenerator[list[str], None]:
    for item in items:
        yield [item, item + "!"]


async def boxes(n: int) -> AsyncIterator[Box]:
    for i in range(n):
        await asyncio.sleep(0)
        yield Box("box" + str(i), i * 10)


async def evens(limit: int) -> AsyncIterator[int]:
    async for i in count(limit):
        if i % 2 == 0:
            yield i


async def failing(n: int) -> AsyncIterator[int]:
    for i in range(n):
        if i == 2:
            raise ValueError("bad " + str(i))
        yield i


async def sums() -> None:
    total = 0
    async for i in count(4):
        total += i
    print(total)
    async for w in words("a bc def"):
        print(w)
    async for pair in pairs(["x", "y"]):
        print(pair)
    async for b in boxes(3):
        print(b.label, b.size)


async def stepping() -> None:
    it = count(3)
    print(await anext(it))
    print(await anext(it))
    async for rest in it:
        print("rest", rest)
    try:
        await anext(it)
    except StopAsyncIteration:
        print("done")


async def leaving() -> None:
    stopped = -1
    async for j in count(10):
        stopped = j
        if j == 2:
            break
    else:
        print("never")
    print("stopped at", stopped)
    async for k in count(2):
        print("k", k)


async def nested() -> None:
    async for e in evens(7):
        print("even", e)
    try:
        async for f in failing(5):
            print("f", f)
    except ValueError as err:
        print("caught", err)
    gens = count(2)
    async for a in gens:
        async for c in count(2):
            print(a, c)


async def over(items: list[str], more: list[str]) -> AsyncIterator[str]:
    for item in items:
        await asyncio.sleep(0)
        yield item + more[0]


async def first_long(size: int) -> str:
    async for word in over(["ab", "cdef", "g"], ["-", "x" * size]):
        if len(word) > size:
            return word
    async for word in over(["last"], ["!"]):
        print(word)
    return "none"


async def main() -> None:
    print(await first_long(3), await first_long(9))
    await sums()
    await stepping()
    await leaving()
    await nested()


if __name__ == "__main__":
    asyncio.run(main())
