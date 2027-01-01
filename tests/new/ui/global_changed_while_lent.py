from typing import Self

from typethon import inout

ROWS: list[list[str]] = [["a"]]
LOG: list[list[str]] = [["first"]]


class Ends:
    def __init__(self, number: int) -> None:
        self.number: int = number

    def __del__(self) -> None:
        global LOG
        LOG.clear()


class Table:
    def __init__(self) -> None:
        self.rows: list[int] = [1, 2]

    def reset(self: inout[Self]) -> None:
        self.rows = []

    def visit(self: inout[Self]) -> None:
        for row in self.rows:
            restart()
            print(row)


TABLE: Table = Table()


def restart() -> None:
    global TABLE
    TABLE.reset()


def wipe() -> None:
    global ROWS
    ROWS.clear()


def part(rows: inout[list[list[str]]]) -> None:
    first = rows[0]
    wipe()
    print(first[0])
    rows.append(["b"])


def main() -> None:
    global ROWS, TABLE
    part(ROWS)
    TABLE.visit()
    ends = [Ends(1), Ends(2)]
    row = LOG[0]
    ends.clear()
    print(row[0])
    ends = [Ends(3)]
    kept = LOG[0]
    ends = [one for one in ends if one.number > 5]
    print(kept)


if __name__ == "__main__":
    main()
