import asyncio
import copy
from collections.abc import Iterator, Sequence
from typing import TypeVar

from typethon import borrow

T = TypeVar("T")


def longest(a: Sequence[T], b: Sequence[T], fill: T) -> Iterator[tuple[T, T]]:
    for i in range(max(len(a), len(b))):
        left = a[i] if i < len(a) else fill
        right = b[i] if i < len(b) else fill
        yield copy.deepcopy(left), copy.deepcopy(right)


def running(xs: Sequence[int]) -> Iterator[int]:
    total = 0
    for x in xs:
        total += x
        yield total


async def later(xs: Sequence[T], fill: T) -> borrow[T]:
    await asyncio.sleep(0)
    return xs[0] if len(xs) > 0 else fill


async def main() -> None:
    dash = "-"
    print(list(longest(["a", "b"], ["c"], dash)), dash)
    print(list(longest([1], [2, 3], 0)))
    xs = [1, 2, 3]
    print(list(running(xs)), list(running([4, 5])), xs)
    print(await later(["x"], "y"), await later(xs, 9))
    names = ["n"]
    print(await later(names, dash), names, dash)


if __name__ == "__main__":
    asyncio.run(main())
