from typing import Self

from typethon import inout


class Table:
    def __init__(self) -> None:
        self.rows: list[int] = [3, 1]
        self.kept: list[int] = []

    def add(self: inout[Self], value: int) -> str:
        before = self.rows
        self.rows = before + [value]
        return f"{len(before)} -> {len(self.rows)}"

    def emptied(self: inout[Self]) -> int:
        before = self.rows
        self.rows = self.kept = []
        return len(before)


def main() -> None:
    table = Table()
    print(table.add(7), table.add(8), table.rows)
    print(table.emptied(), table.rows, table.kept)


if __name__ == "__main__":
    main()
