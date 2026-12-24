from typethon import borrow
from typethon import inout
from typing import Self
import asyncio
from collections.abc import Iterator


class Row:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Room:
    def __init__(self) -> None:
        self.rows: list[Row] = [Row("a"), Row("b")]

    def add(self: inout[Self], name: str) -> None:
        self.rows.append(Row(name))

    def first(self) -> borrow[Row]:
        return self.rows[0]

    def names(self) -> Iterator[str]:
        for row in self.rows:
            yield row.name

    async def show(self) -> str:
        text = ""
        for name in self.names():
            await asyncio.sleep(0)
            text += name
        return text


room = Room()


async def main() -> None:
    global room
    room.add("c")
    print(await room.show())


if __name__ == "__main__":
    asyncio.run(main())
