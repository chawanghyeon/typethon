from typing import Self

from typethon import inout


class Buffer:
    def __init__(self) -> None:
        self.rows: list[str] = []
        self.seen: dict[str, int] = {"a": 1}

    def clear(self: inout[Self]) -> None:
        self.rows = []

    def fill(self: inout[Self]) -> None:
        push = self.rows.append
        push("one")
        self.clear()
        push("two")

    def count(self) -> int:
        look = self.seen.get
        print(look)
        return 1


def shouted(words: list[str]) -> str:
    join = "-".join
    print(join)
    return join(words)


def size(n: int) -> int:
    return n.width


def main() -> None:
    buffer = Buffer()
    buffer.fill()
    print(buffer.count(), shouted(buffer.rows), size(3))


if __name__ == "__main__":
    main()
