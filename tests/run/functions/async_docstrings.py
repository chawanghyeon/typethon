import asyncio
from typing import Self

from typethon import inout


class Room:
    """A room of names."""

    def __init__(self) -> None:
        self.names: list[str] = []

    async def enter(self: inout[Self], name: str) -> int:
        """Add a name after a pause, and give how many there are."""
        await asyncio.sleep(0)
        self.names.append(name)
        return len(self.names)

    async def nothing(self) -> None:
        """Do nothing."""


async def fill(room: inout[Room], name: str) -> None:
    """Enter twice."""
    for _ in range(2):
        await room.enter(name)


room = Room()


async def main() -> None:
    """Run every part."""
    global room
    tasks = [asyncio.create_task(fill(room, name)) for name in ("a", "b")]
    for task in tasks:
        await task
    await room.nothing()
    print(await room.enter("c"), room.names)


if __name__ == "__main__":
    asyncio.run(main())
