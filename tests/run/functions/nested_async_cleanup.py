import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Iterator
from contextlib import aclosing

from typethon import own


def later() -> Iterator[str]:
    yield from_words(["late", "r"])
    yield "end"


def from_words(words: list[str]) -> str:
    return "-".join(words)


class Feed:
    def __init__(self, names: own[list[str]]) -> None:
        self.names: list[str] = names

    async def read(self, limit: int) -> int:
        async def rows() -> AsyncIterator[str]:
            for i in range(limit):
                await asyncio.sleep(0)
                yield f"row {i}"

        count = 0
        async for row in rows():
            print(row, self.names[count])
            count += 1
        return count


async def main() -> None:
    prefix = "event" + str(1)
    names = ["a" * 3, "b" * 3, "c" * 3]

    async def events() -> AsyncGenerator[str, None]:
        try:
            for name in names:
                yield f"{prefix}:{name}"
                await asyncio.sleep(0)
        finally:
            print("closed", len(names))

    async with aclosing(events()) as source:
        async for event in source:
            print(event)
            if event.endswith("bbb"):
                break
    print(prefix)
    print(await Feed(["x", "y", "z"]).read(2))
    print([word.upper() for word in later()])


if __name__ == "__main__":
    asyncio.run(main())
