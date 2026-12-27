from typing import Generic, TypeVar

from typethon import borrow, own

T = TypeVar("T")


class Box(Generic[T]):
    def __init__(self, items: own[list[T]]) -> None:
        self.items: list[T] = items

    def size(self) -> int:
        return len(self.items)


B = TypeVar("B", bound=Box)


def larger(a: B, b: B) -> borrow[B]:
    return a if a.size() >= b.size() else b


def larger_box(a: Box[T], b: Box[T]) -> borrow[Box[T]]:
    return a if a.size() >= b.size() else b


def main() -> None:
    print(larger(Box([1]), Box([2, 3])).size())
    print(larger_box(Box([1]), Box([2, 3])).size())


if __name__ == "__main__":
    main()
