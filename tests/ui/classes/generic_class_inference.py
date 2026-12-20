from dataclasses import dataclass
from typing import Generic, TypeVar


@dataclass
class Shape:
    name: str


T = TypeVar("T")
S = TypeVar("S", bound=Shape)


@dataclass
class Pair(Generic[T, S]):
    first: T
    second: S


@dataclass
class Box(Generic[T]):
    items: list[T]


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []


def bound() -> None:
    wrong: Pair[int, int] = Pair(1, Shape("a"))
    print(wrong)


def field() -> None:
    p: Pair[int, Shape] = Pair(1, 2)
    print(p)


def outside() -> None:
    print(Pair(1, 2))


def unknown() -> None:
    empty = Box([])
    print(empty)


def unnamed() -> None:
    stack = Stack()
    print(stack.items)


def main() -> None:
    bound()
    field()
    outside()
    unknown()
    unnamed()


if __name__ == "__main__":
    main()
