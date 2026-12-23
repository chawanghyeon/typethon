from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Item:
    n: int


def key(k: int) -> int:
    print("key", k)
    return k


class Desk:
    def __init__(self) -> None:
        self.rows: dict[int, Item] = {}
        self.taken: int = 0

    @property
    def free(self) -> int:
        print("free", self.taken)
        return self.taken + 1

    def put(self: inout[Self]) -> int:
        item = Item(7)
        self.rows[self.free] = item
        item.n += 1
        return item.n


def main() -> None:
    table: dict[int, Item] = {}
    item = Item(1)
    table[key(3)] = item
    item.n += 1
    print(item, table)
    groups: dict[int, list[Item]] = {1: []}
    other = Item(5)
    groups[key(1)].append(other)
    other.n += 1
    print(other, groups)
    desk = Desk()
    print(desk.put(), desk.rows)


if __name__ == "__main__":
    main()
