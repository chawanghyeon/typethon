from typethon import inout
from typing import Self
import asyncio


class Room:
    def __init__(self) -> None:
        self.rows: list[list[int]] = [[1], [2]]

    async def show(self) -> int:
        total = 0
        for row in self.rows:
            await asyncio.sleep(0)
            total += len(row)
        return total

    def add(self: inout[Self], row: list[int]) -> None:
        self.rows.append([len(row)])


room = Room()


async def main() -> None:
    global room
    room.add([1])
    print(await room.show())


if __name__ == "__main__":
    asyncio.run(main())
