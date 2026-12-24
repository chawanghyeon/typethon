import asyncio
from collections.abc import Iterator
from typing import Protocol


class Source(Protocol):
    async def fetch(self, key: str) -> str: ...

    def parts(self, n: int) -> Iterator[int]: ...


class Fake:
    async def fetch(self, key: str) -> str:
        await asyncio.sleep(0)
        return key * 2

    def parts(self, n: int) -> Iterator[int]:
        yield n
        yield n + 1


async def load(source: Source) -> str:
    print(list(source.parts(2)))
    return await source.fetch("a")


async def main() -> None:
    print(await load(Fake()))


if __name__ == "__main__":
    asyncio.run(main())
