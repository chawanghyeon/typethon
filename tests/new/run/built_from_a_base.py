from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, TypeVar

from typethon import inout, own

T = TypeVar("T")


@dataclass
class Animal:
    name: str
    legs: int = 4


class Dog(Animal):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.tricks: list[str] = []


class Puppy(Dog):
    def __init__(self, name: str, weeks: int) -> None:
        Dog.__init__(self, name)
        self.weeks: int = weeks


@dataclass
class BadLine(Exception):
    text: str
    line: int = 1
    seen: bool = False

    def __post_init__(self) -> None:
        self.seen = self.line > 1


@dataclass
class Leaf:
    names: list[str] = field(default_factory=list)


@dataclass
class Twig:
    tags: list[str]
    leaf: Leaf | None = None


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout[Stack[T]], item: own[T]) -> None:
        self.items.append(item)


class Loud(Stack[int]):
    def __init__(self) -> None:
        super().__init__()
        self.said: int = 0


def fill(s: inout[Stack[int]]) -> None:
    s.push(1)
    s.push(2)


def renamed(x: own[Leaf | Twig]) -> list[str]:
    if isinstance(x, Leaf):
        x.names = ["new"]
        return x.names
    if x.leaf is not None:
        x.leaf.names = ["inner"]
        return x.leaf.names
    x.tags = [*x.tags, "t"]
    return x.tags


def main() -> None:
    rex = Dog("rex")
    print(rex, rex != Dog("bo"), rex == Dog("rex"), Puppy("c", 3) == Puppy("c", 4))
    try:
        raise BadLine(" x ", 3)
    except BadLine as e:
        print(e, repr(e), e.line, e.seen)
    try:
        raise BadLine(text="y")
    except BadLine as e:
        print(f"[{e}]", repr(e))
    loud = Loud()
    fill(loud)
    print(loud.items, loud.said, list(), len(set()))
    print(renamed(Leaf(["a"])), renamed(Twig(["b"])), renamed(Twig(["b"], Leaf())))


if __name__ == "__main__":
    main()
