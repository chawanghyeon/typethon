from typethon import inout
from typing import Self
import asyncio


class Room:
    def __init__(self) -> None:
        self.rows: list[list[int]] = [[1], [2]]

    async def first(self) -> int:
        row = self.rows[0]
        await asyncio.sleep(0)
        return len(row)

    def drop(self: inout[Self]) -> None:
        self.rows.pop(0)


room = Room()


async def main() -> None:
    global room
    print(await room.first())
    room.drop()


if __name__ == "__main__":
    asyncio.run(main())
