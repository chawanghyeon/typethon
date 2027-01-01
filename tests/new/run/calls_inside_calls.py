import asyncio
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


class Room:
    def __init__(self) -> None:
        self.name: str = "room"

    async def show(self, number: int) -> int:
        await asyncio.sleep(0)
        print(self.name, number)
        return number


def size(items: list[T]) -> int:
    return len(items)


def longer() -> Callable[[int], int]:
    xs = [1, 2]
    ys = ["a"]
    n = size(xs)
    return lambda k: k + len(ys) + n


async def main() -> None:
    room = Room()
    await room.show(await asyncio.sleep(0, 5))
    print(await room.show(await room.show(6)))
    print(longer()(3))


if __name__ == "__main__":
    asyncio.run(main())
