from typethon import borrow
from dataclasses import dataclass


@dataclass
class Item:
    n: int


def first(items: list[Item]) -> borrow[Item]:
    return items[0]


def bump(items: list[Item]) -> None:
    first(items).n += 1


def twice(items: list[Item]) -> None:
    item = first(items)
    item.n += 1


def main() -> None:
    items = [Item(1)]
    item = first(items)
    other = items[0]
    item.n = 2
    print(other)
    bump(items)
    twice(items)


if __name__ == "__main__":
    main()
