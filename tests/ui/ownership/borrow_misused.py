import asyncio
import copy
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from typethon import borrow, inout, own


@dataclass
class Item:
    n: int


def fresh(items: list[Item], at: int) -> borrow[Item]:
    if at < 0:
        return Item(at)
    return items[at]


def local(n: int) -> borrow[Item]:
    made = Item(n)
    return made


def handed(items: own[list[Item]]) -> borrow[Item]:
    return items[0]


def each(items: list[Item]) -> borrow[Iterator[Item]]:
    yield from items


def lent(item: borrow[Item]) -> int:
    return item.n


def changed(item: Item) -> inout[Item]:
    return copy.deepcopy(item)


def first(items: list[Item]) -> borrow[Item]:
    return items[0]


def applied(f: Callable[[list[Item]], Item], items: list[Item]) -> int:
    return f(items).n


async def later(item: Item) -> borrow[Item]:
    await asyncio.sleep(0)
    return item


async def main() -> None:
    items = [Item(1)]
    print(applied(first, items))
    task = asyncio.create_task(later(items[0]))
    print(await task)
    kept = first(items)
    items.append(Item(2))
    print(kept)


if __name__ == "__main__":
    asyncio.run(main())
