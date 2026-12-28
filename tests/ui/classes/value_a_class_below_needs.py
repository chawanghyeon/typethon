from typing import Self

from typethon import inout


class Plant:
    size = 1

    def grow(self: inout[Self]) -> None:
        self.size = self.size + 1


class Tree(Plant):
    size = 10


class Counted:
    hits = 0

    def hit(self: inout[Self]) -> None:
        self.hits += 1


class Page(Counted):
    def __init__(self, title: str) -> None:
        self.title: str = title


class Row:
    WIDTH = 4
    left = WIDTH * 2

    def take(self: inout[Self], n: int) -> None:
        self.left -= n


class Walker:
    step = 2

    def hurry(self: inout[Self]) -> None:
        self.step = 5

    @classmethod
    def usual(cls) -> int:
        return cls.step


def main() -> None:
    tree = Tree()
    tree.grow()
    page = Page("home")
    page.hit()
    row = Row()
    row.take(3)
    walker = Walker()
    walker.hurry()
    print(tree.size, page.hits, row.left, walker.step, Walker.usual())


if __name__ == "__main__":
    main()
