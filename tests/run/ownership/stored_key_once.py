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
        key = self.free
        self.rows[key] = item
        item = self.rows[key]
        item.n += 1
        return item.n


def main() -> None:
    table: dict[int, Item] = {}
    item = Item(1)
    key2 = key(3)
    table[key2] = item
    item = table[key2]
    item.n += 1
    print(item, table)
    groups: dict[int, list[Item]] = {1: []}
    other = Item(5)
    key3 = key(1)
    groups[key3].append(other)
    other = groups[key3][-1]
    other.n += 1
    print(other, groups)
    desk = Desk()
    print(desk.put(), desk.rows)


if __name__ == "__main__":
    main()
