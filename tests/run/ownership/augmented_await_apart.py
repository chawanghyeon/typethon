import asyncio
from dataclasses import dataclass


@dataclass
class Node:
    n: int


class Journal:
    def __init__(self, text: str) -> None:
        self.text = text
        self.reads = 0
        self.node = Node(1)

    async def fetch(self) -> str:
        await asyncio.sleep(0)
        self.reads += 1
        return "b"

    async def counted(self) -> int:
        await asyncio.sleep(0)
        self.reads += 1
        return 5

    def copied(self) -> str:
        self.reads += 1
        other = Journal("z")
        other.text = "y"
        return other.text

    async def grow(self) -> None:
        self.text += await self.fetch()
        self.node.n += await self.counted()
        self.node = Node(self.node.n + 1)

    def join(self) -> None:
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
