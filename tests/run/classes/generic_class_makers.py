import copy
from typing import Generic, TypeVar

from typethon import own

K = TypeVar("K")
T = TypeVar("T")


class Box(Generic[T]):
    def __init__(self, items: own[list[T]]) -> None:
        self.items: list[T] = items

    @classmethod
    def of(cls, item: own[T]) -> "Box[T]":
        return cls([item])

    @classmethod
    def twice(cls, item: T, note: str = "twice") -> "Box[T]":
        print(note)
        return cls([copy.deepcopy(item), copy.deepcopy(item)])

    @classmethod
    def empty(cls) -> "Box[T]":
        return cls([])

    @staticmethod
    def blank(n: int) -> int:
        items: list[T] = []
        return len(items) + n

    @staticmethod
    def label() -> str:
        return "box"

    def again(self) -> int:
        return Box[T].blank(len(self.items)) + self.blank(1)


class Pair(Generic[K, T]):
    def __init__(self, key: own[K], value: own[T]) -> None:
        self.key: K = key
        self.value: T = value

    @staticmethod
    def made(value: own[T], key: own[K]) -> "Pair[K, T]":
        return Pair(key, value)


def counted(item: own[T]) -> int:
    box = Box.of(item)
    return Box[T].blank(len(box.items)) + box.blank(1)


def size(box: Box[int]) -> int:
    return len(box.items)


def main() -> None:
    one = Box.of(5)
    print(one.items, one.again(), Box.label())
    print(Box.of("a").items, Box.twice([1]).items, Box.twice(2.5, note="more").items)
    made = Pair.made(1, "k")
    print(made.key, made.value)
    empty: Box[int] = Box.empty()
    empty.items.append(3)
    print(empty.items, size(empty))
    print(Box[str].blank(2), Box[int].empty().items, counted("x"))


if __name__ == "__main__":
    main()
