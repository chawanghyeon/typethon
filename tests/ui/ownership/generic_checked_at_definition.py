from collections.abc import Iterator
from typing import Generic, Self, TypeVar

from typethon import inout

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


def first(xs: list[T]) -> T:
    return xs[0]


def each(xs: list[T]) -> Iterator[T]:
    for x in xs:
        yield x


def keys(d: dict[K, V]) -> list[K]:
    return [k for k in d]


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout[Self], item: T) -> None:
        self.items.append(item)

    def never_called(self) -> T:
        return self.items[-1]


def main() -> None:
    stack: Stack[int] = Stack()
    stack.push(3)
    print(first([1, 2]), list(each([1])), keys({"a": 1}), stack.items)


if __name__ == "__main__":
    main()
