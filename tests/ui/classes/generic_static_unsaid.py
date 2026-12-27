from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")


class Box(Generic[T]):
    def __init__(self, items: own[list[T]]) -> None:
        self.items: list[T] = items

    @staticmethod
    def blank(n: int) -> int:
        items: list[T] = []
        return len(items) + n

    @classmethod
    def empty(cls) -> "Box[T]":
        return cls([])

    @classmethod
    def count(cls) -> int:
        return cls.blank(1)


class Sub(Box[T]):
    pass


def main() -> None:
    print(Box.blank(2))
    print(Sub.blank(3))
    print(Box.count())
    print(Box.empty().items)
    print(Box[int].blank(2), Box(["x"]).items)


if __name__ == "__main__":
    main()
