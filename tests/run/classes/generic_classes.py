import copy
from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout[Self], item: own[T]) -> None:
        self.items.append(item)

    def pop(self: inout[Self]) -> T:
        return self.items.pop()

    def peek(self) -> borrow[T | None]:
        if not self.items:
            return None
        return self.items[-1]

    def size(self) -> int:
        return len(self.items)


@dataclass
class Pair(Generic[K, V]):
    first: K
    second: V

    def swapped(self) -> "Pair[V, K]":
        return Pair(copy.deepcopy(self.second), copy.deepcopy(self.first))


@dataclass
class Node(Generic[T]):
    value: T
    next: "Node[T] | None" = None


class Box(Generic[T]):
    def __init__(self, value: own[T]) -> None:
        self.value: T = value

    def get(self) -> borrow[T]:
        return self.value


def drain(s: inout[Stack[T]]) -> list[T]:
    out: list[T] = []
    while s.size() > 0:
        out.append(s.pop())
    return out


def length(node: Node[T]) -> int:
    count = 1
    current = node.next
    while current is not None:
        count += 1
        current = current.next
    return count


def main() -> None:
    numbers: Stack[int] = Stack()
    numbers.push(1)
    numbers.push(2)
    words = Stack[str]()
    words.push("a")
    print(numbers.peek(), words.peek(), numbers.size())
    print(drain(numbers), numbers.peek(), words.pop())
    pair = Pair(1, "one")
    print(pair, pair.swapped(), pair.swapped().first.upper())
    chain = Node(1, Node(2, Node(3)))
    print(length(chain), chain.next)
    box = Box(2.5)
    names = Box("xy")
    print(box.get() * 2, names.get()[1], Box(Pair("k", 0)).value)


if __name__ == "__main__":
    main()
