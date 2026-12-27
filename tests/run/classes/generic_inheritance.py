import copy
from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")
K = TypeVar("K")


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout[Self], item: own[T]) -> None:
        self.items.append(item)

    def top(self) -> borrow[T]:
        return self.items[-1]

    def size(self) -> int:
        return len(self.items)

    def describe(self) -> str:
        return f"{self.size()} items"


class IntStack(Stack[int]):
    def total(self) -> int:
        return sum(self.items)

    def describe(self) -> str:
        return f"ints summing to {self.total()}"


class NamedStack(Stack[T]):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name: str = name

    def label(self) -> str:
        return f"{self.name}: {self.size()}"


class Pairs(NamedStack[tuple[K, K]]):
    def firsts(self) -> list[K]:
        return copy.deepcopy([a for a, _ in self.items])


@dataclass
class Entry(Generic[K, T]):
    key: K
    value: T

    def show(self) -> str:
        return f"{self.key}={self.value}"


@dataclass
class Scored(Entry[str, T]):
    score: int

    def show(self) -> str:
        return super().show() + f" ({self.score})"


def report(s: Stack[int]) -> str:
    return s.describe()


def main() -> None:
    s = IntStack()
    s.push(3)
    s.push(4)
    plain: Stack[int] = Stack()
    plain.push(1)
    print(s.top(), s.total(), report(s), report(plain))
    n: NamedStack[str] = NamedStack("words")
    n.push("a")
    print(n.label(), n.top())
    m = NamedStack[float]("nums")
    m.push(2.5)
    print(m.label(), m.top())
    p: Pairs[int] = Pairs("pairs")
    p.push((1, 2))
    p.push((3, 4))
    print(p.label(), p.firsts())
    print(Scored("a", 1.5, 3).show(), Scored("b", [1], 0))


if __name__ == "__main__":
    main()
