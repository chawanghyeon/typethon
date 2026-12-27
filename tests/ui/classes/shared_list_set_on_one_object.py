from typing import Self

from typethon import inout


class Log:
    entries: list[str] = []

    def __init__(self, name: str) -> None:
        self.name: str = name

    def add(self: inout[Self], text: str) -> None:
        self.entries.append(self.name + " " + text)

    def reset(self: inout[Self]) -> None:
        self.entries = []


class Page:
    seen: set[int] = set()
    size = 1

    def turn(self: inout[Self], n: int) -> None:
        self.seen = self.seen | {n}
        self.size = n


class Own:
    items: list[int] = []

    def __init__(self) -> None:
        self.items = [1]


def main() -> None:
    a, b = Log("a"), Log("b")
    a.add("one")
    b.add("two")
    print(a.entries, b.entries)
    a.reset()
    page = Page()
    page.turn(3)
    print(a.entries, b.entries, page.seen, page.size, Own().items)


if __name__ == "__main__":
    main()
