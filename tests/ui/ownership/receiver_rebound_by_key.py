from typethon import inout
from typing import Self
class Table:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.held: dict[int, int] = {}

    def __setitem__(self: inout[Self], key: int, value: int) -> None:
        self.held[key] = value


class Desk:
    def __init__(self) -> None:
        self.table: Table = Table("old")

    def fresh(self: inout[Self]) -> int:
        self.table = Table("new")
        return 1

    def put(self: inout[Self]) -> None:
        self.table[self.fresh()] = 5


def variable() -> None:
    table = Table("old")

    def swap() -> int:
        nonlocal table
        table = Table("new")
        return 1

    table[swap()] = 5
    print(table.name, table.held)


def listed() -> None:
    xs = [1, 2]

    def swap() -> int:
        nonlocal xs
        xs = [3, 4]
        return 1

    xs[swap()] = 5
    print(xs)


def main() -> None:
    desk = Desk()
    desk.put()
    variable()
    listed()


if __name__ == "__main__":
    main()
