from typethon import inout
from typing import Self
import asyncio
from collections.abc import Callable


class Room:
    def __init__(self) -> None:
        self.rows: list[list[int]] = [[1], [2]]

    def add(self: inout[Self]) -> None:
        self.rows.append([3])


room = Room()


async def later(size: Callable[[int], int]) -> int:
    await asyncio.sleep(0)
    return size(1)


async def show(shown: Room) -> int:
    row = shown.rows[0]
    return await later(lambda i: len(row) + i)


async def main() -> None:
    global room
    room.add()
    print(await show(room))


if __name__ == "__main__":
    asyncio.run(main())
