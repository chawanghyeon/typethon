import asyncio
from typing import Self

from typethon import inout

SEEN: set[int] = {1, 2, 3}


class Room:
    def __init__(self) -> None:
        self.names: set[str] = {"ann"}
        self.kinds: frozenset[str] = frozenset({"small"})

    def add(self: inout[Self], name: str) -> None:
        self.names.add(name)

    async def show(self) -> None:
        total = 0
        for _ in self.names:
            await asyncio.sleep(0)
            total += 1
        print(total)

    async def describe(self) -> None:
        for kind in self.kinds:
            print(kind)
            await asyncio.sleep(0)


ROOM = Room()


async def walk() -> None:
    count = 0
    for _ in SEEN:
        count += 1
        await asyncio.sleep(0)
    print(count)


async def numbered() -> None:
    for i, _ in enumerate(SEEN):
        await asyncio.sleep(0)
        print(i)


async def copied() -> None:
    for x in list(SEEN):
        await asyncio.sleep(0)
        print(x)


async def grow() -> None:
    global SEEN, ROOM
    await asyncio.sleep(0)
    ROOM.add("bob")
    for i in range(100, 140):
        SEEN.add(i)


async def main() -> None:
    await asyncio.gather(walk(), numbered(), copied(), ROOM.show(), ROOM.describe(), grow())


if __name__ == "__main__":
    asyncio.run(main())
