import asyncio
from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Node:
    n: int


class Journal:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.reads: int = 0
        self.node: Node = Node(1)

    async def fetch(self: inout[Self]) -> str:
        await asyncio.sleep(0)
        self.reads += 1
        return "b"

    async def counted(self: inout[Self]) -> int:
        await asyncio.sleep(0)
        self.reads += 1
        return 5

    def copied(self: inout[Self]) -> str:
        self.reads += 1
        other = Journal("z")
        other.text = "y"
        return other.text

    async def grow(self: inout[Self]) -> None:
        self.text += await self.fetch()
        self.node.n += await self.counted()
        self.node = Node(self.node.n + 1)

    def join(self: inout[Self]) -> None:
        self.text += self.copied()


async def worker(name: str) -> None:
    journal = Journal(name)
    await journal.grow()
    journal.join()
    print(journal.text, journal.reads, journal.node)


async def main() -> None:
    first = asyncio.create_task(worker("p"))
    second = asyncio.create_task(worker("q"))
    await first
    await second
    await worker("r")


if __name__ == "__main__":
    asyncio.run(main())
