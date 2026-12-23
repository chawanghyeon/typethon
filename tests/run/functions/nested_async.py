import asyncio
from collections.abc import AsyncIterator, Iterator

from typethon import own


async def labels(prefix: str, words: list[str]) -> list[str]:
    async def show(word: str) -> str:
        await asyncio.sleep(0)
        return prefix + word + str(len(words))

    out: list[str] = []
    for word in words:
        out.append(await show(word))
    return out


async def numbered(prefix: str, count: int) -> list[str]:
    async def events() -> AsyncIterator[str]:
        for i in range(count):
            await asyncio.sleep(0)
            yield prefix + str(i)

    out: list[str] = []
    async for event in events():
        out.append(event)
    return out


async def joined(words: own[list[str]]) -> str:
    async def each() -> AsyncIterator[str]:
        for word in words:
            yield word.upper()

    return ",".join([w async for w in each()])


def squares(n: int) -> Iterator[int]:
    for i in range(n):
        yield i * i


def names(items: list[str]) -> Iterator[str]:
    for item in items:
        yield item + "!"


async def main() -> None:
    print(await labels("a-", ["x", "yy"]))
    print(await numbered("n", 3))
    print(await joined(["p", "q"]))
    print(list(squares(4)))
    print([n for n in names(["u", "v"])])


if __name__ == "__main__":
    asyncio.run(main())
