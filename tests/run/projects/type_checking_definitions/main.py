from __future__ import annotations

from typing import TYPE_CHECKING

from typethon import borrow, own

if TYPE_CHECKING:
    from collections.abc import Iterable
    from typing import Protocol, TypeAlias, TypeVar

    K = TypeVar("K")

    class Keyed(Protocol):
        def keys(self) -> list[str]: ...

    Names = list[str]
    Counts: TypeAlias = dict[str, int]


class Box:
    def __init__(self, held: own[Names]) -> None:
        self.held: list[str] = held

    def keys(self) -> list[str]:
        return [*self.held]


def total(k: Keyed) -> int:
    return len(k.keys())


def count(items: Iterable[str]) -> Counts:
    found: Counts = {}
    for item in items:
        found[item] = found.get(item, 0) + 1
    return found


def first(items: list[K]) -> borrow[K]:
    return items[0]


def main() -> None:
    print(total(Box(["a", "b"])))
    print(count(["x", "y", "x"]), first([3, 4]), first(["p"]))


if __name__ == "__main__":
    main()
