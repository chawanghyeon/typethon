import asyncio
from dataclasses import dataclass

from typethon import borrow


@dataclass
class Item:
    name: str


def pick(items: list[Item], at: int) -> borrow[Item]:
    if at >= len(items):
        raise IndexError(f"no item {at}")
    return items[at]


async def fetched(items: list[Item], at: int) -> borrow[Item]:
    await asyncio.sleep(0)
    return pick(items, at)


def called() -> None:
    items, others = [Item("a")], [Item("b")]
    first = pick(items, 0)
    try:
        first = pick(others, 9)
    except IndexError:
        items.clear()
    print(first.name)


async def awaited() -> None:
    items, others = [Item("a")], [Item("b")]
    first = await fetched(items, 0)
    try:
        first = await fetched(others, 9)
    except IndexError:
        items.clear()
    print(first.name)


def main() -> None:
    called()
    asyncio.run(awaited())


if __name__ == "__main__":
    main()
