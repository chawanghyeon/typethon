from typing import Self

from typethon import inout


class Buffer:
    def __init__(self) -> None:
        self.rows: list[str] = ["one"]

    def reset(self: inout[Self]) -> None:
        self.rows = []

    def clear(self: inout[Self]) -> None:
        self.reset()

    def flush(self: inout[Self]) -> int:
        rows = self.rows
        self.clear()
        return len(rows)

    def fill(self: inout[Self]) -> None:
        push = self.rows.append
        push("two")
        self.clear()
        push("three")


def turn(rows: inout[list[list[int]]]) -> None:
    rows.reverse()


def first_of(rows: inout[list[list[int]]]) -> int:
    first = rows[0]
    turn(rows)
    return len(first)


def main() -> None:
    buffer = Buffer()
    buffer.fill()
    print(buffer.flush(), buffer.rows)
    print(first_of([[1], [2, 3]]))


if __name__ == "__main__":
    main()
