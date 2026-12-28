from typing import Self

from typethon import inout


class Table:
    class Cursor:
        def __init__(self, rows: list[int]) -> None:
            self.rows: list[int] = list(rows)

        def rewind(self: inout[Self]) -> None:
            self.place = 0

        def step(self: inout[Self]) -> int:
            self.place += 1
            return self.rows[self.place - 1]

    def __init__(self, name: str) -> None:
        self.name: str = name


def main() -> None:
    cursor = Table.Cursor([3, 5, 8])
    cursor.rewind()
    print(Table("sizes").name, cursor.step(), cursor.step())


if __name__ == "__main__":
    main()
