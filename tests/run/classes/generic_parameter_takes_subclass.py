from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout[Self], item: own[T]) -> None:
        self.items.append(item)

    def pop(self: inout[Self]) -> T:
        return self.items.pop()


class IntStack(Stack[int]):
    def pop(self: inout[Self]) -> int:
        return super().pop() * 10


@dataclass
class Holder(Generic[T]):
    stack: Stack[T]
    spare: Stack[T] | None = None


def drain(s: inout[Stack[T]]) -> list[T]:
    out: list[T] = []
    while s.items:
        out.append(s.pop())
    return out


def size(s: Stack[T]) -> int:
    return len(s.items)


def size_or_none(s: Stack[T] | None, other: Stack[T]) -> int:
    return len(other.items) if s is None else len(s.items)


def main() -> None:
    s = IntStack()
    s.push(1)
    s.push(2)
    plain: Stack[int] = Stack()
    plain.push(7)
    print(size(s), size(plain), size(IntStack()), size_or_none(s, plain), size_or_none(None, s))
    print(drain(s), size(s), drain(plain))
    s.push(3)
    held = Holder(s, IntStack())
    print(held.stack.pop(), held.spare is None)


if __name__ == "__main__":
    main()
