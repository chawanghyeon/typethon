import copy
from collections.abc import Iterator
from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


def first(xs: list[T]) -> borrow[T]:
    return xs[0]


def each(xs: list[T]) -> Iterator[T]:
    for x in xs:
        yield copy.deepcopy(x)


def keys(d: dict[K, V]) -> list[K]:
    return [copy.deepcopy(k) for k in d]


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout[Self], item: own[T]) -> None:
        self.items.append(item)

    def last(self) -> borrow[T]:
        return self.items[-1]


def main() -> None:
    stack: Stack[int] = Stack()
    stack.push(3)
    names: Stack[list[str]] = Stack()
    names.push(["a"])
    print(first([1, 2]), first(["x"]), first([[1]]), list(each([1])), list(each([[2]])))
    print(keys({"a": 1}), stack.last(), names.last())


if __name__ == "__main__":
    main()
