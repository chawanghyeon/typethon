import asyncio
from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Room:
    name: str
    size: int


ROOMS: list[Room] = [Room("a", 1)]


async def grows() -> None:
    global ROOMS
    for n in range(100):
        ROOMS.append(Room(str(n), n))
        await asyncio.sleep(0)


async def reads() -> None:
    first = ROOMS[0]
    await asyncio.sleep(0)
    print(first.name)


async def loops() -> None:
    for room in ROOMS:
        await asyncio.sleep(0)
        print(room.name)
        break


async def direct() -> None:
    for room in ROOMS:
        await grows()
        print(room.name)
        break


async def whole() -> None:
    for room in ROOMS:
        print(room.name)
        await asyncio.sleep(0)


async def lent(rooms: list[Room]) -> None:
    first = rooms[0]
    await asyncio.sleep(0)
    print(first.name)


async def main() -> None:
    await asyncio.gather(reads(), grows(), loops(), whole())
    await direct()
    await lent(ROOMS)


def many() -> Iterator[int]:
    global ROOMS
    for n in range(100):
        ROOMS.append(Room(str(n), n))
        yield n


def plain() -> None:
    it = many()
    first = ROOMS[0]
    print(len(list(it)))
    print(first.name)


if __name__ == "__main__":
    asyncio.run(main())
