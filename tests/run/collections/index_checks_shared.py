import asyncio
from collections.abc import Iterator
from typing import Self

from typethon import borrow, inout


class Table:
    def __init__(self) -> None:
        self.rows: list[int] = [1, 2, 3]
        self.nested: list[list[int]] = [[1, 2], [3, 4]]

    def held(self) -> borrow[list[int]]:
        return self.rows

    def shrink(self: inout[Self]) -> None:
        self.rows.pop()


TABLE = Table()
SHARED = [5, 6, 7]


def lent() -> None:
    table = Table()
    n = len(table.rows)
    print(table.rows[n - 1])
    table.held().pop()
    try:
        print(table.rows[n - 1])
    except IndexError as e:
        print("held", e)
    inner = table.nested[0]
    size = len(inner)
    print(table.nested[0][size - 1])
    table.nested[0].clear()
    try:
        print(table.nested[0][size - 1])
    except IndexError as e:
        print("nested", e)


def globals_changed() -> None:
    n = len(SHARED)
    print(SHARED[n - 1])
    drop_shared()
    try:
        print(SHARED[n - 1])
    except IndexError as e:
        print("global", e)


def drop_shared() -> None:
    global SHARED
    SHARED.pop()


async def shrinker() -> None:
    global TABLE
    TABLE.shrink()
    TABLE.shrink()


async def waits() -> None:
    task = asyncio.create_task(shrinker())
    n = len(TABLE.rows)
    print(TABLE.rows[n - 1])
    await asyncio.sleep(0)
    try:
        print(TABLE.rows[n - 1])
    except IndexError as e:
        print("awaited", e)
    await task


def steps(xs: list[int]) -> Iterator[int]:
    n = len(xs)
    for i in range(n):
        yield xs[i]


def sliced(xs: list[list[int]]) -> None:
    top = xs[1:]
    n = len(xs)
    try:
        print(top[n - 1])
    except IndexError as e:
        print("slice", e)
    i = len(top) - 1
    while i >= -len(top):
        print(top[i])
        i -= 1


async def main() -> None:
    lent()
    globals_changed()
    await waits()
    print(list(steps([1, 2])))
    sliced([[1], [2], [3]])


if __name__ == "__main__":
    asyncio.run(main())
