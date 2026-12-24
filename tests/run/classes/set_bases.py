from collections.abc import Iterator, MutableSet, Set
from typing import Self

from typethon import inout


class Tags(Set[str]):
    def __init__(self, items: list[str]) -> None:
        self.items: list[str] = []
        for item in items:
            if item not in self.items:
                self.items.append(item)

    def __contains__(self, value: str) -> bool:  # type: ignore
        return value in self.items

    def __iter__(self) -> Iterator[str]:
        yield from self.items

    def __len__(self) -> int:
        return len(self.items)


class Seen(MutableSet[int]):
    def __init__(self) -> None:
        self.order: list[int] = []

    def __contains__(self, value: int) -> bool:  # type: ignore
        return value in self.order

    def __iter__(self) -> Iterator[int]:
        yield from self.order

    def __len__(self) -> int:
        return len(self.order)

    def add(self: inout[Self], value: int) -> None:
        if value not in self.order:
            self.order.append(value)

    def discard(self: inout[Self], value: int) -> None:
        if value in self.order:
            self.order.remove(value)


def main() -> None:
    a = Tags(["x", "y", "x", "z"])
    b = Tags(["z", "w"])
    print([t for t in a & b], [t for t in a | b], [t for t in a - b], [t for t in a ^ b])
    small = Tags(["z", "x"])
    print(small <= a, small < a, a <= small, a >= small, a > a, a >= a)
    print(a == Tags(["z", "y", "x"]), a != b, a.isdisjoint(b), b.isdisjoint(["x"]), a.isdisjoint(Tags([])))
    seen = Seen()
    for n in [3, 1, 3, 2]:
        seen.add(n)
    print(len(seen), 3 in seen, [n for n in seen])
    seen.remove(1)
    try:
        seen.remove(1)
    except KeyError as e:
        print("missing", e)
    print(seen.pop(), len(seen))
    seen.clear()
    print(len(seen))
    try:
        seen.pop()
    except KeyError:
        print("empty")


if __name__ == "__main__":
    main()
