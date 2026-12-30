from __future__ import annotations

from dataclasses import dataclass


class P:
    def __init__(self, n: int) -> None:
        self.n: int = n


@dataclass
class Node:
    n: int
    left: Node | None = None


class Animal:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def said(self) -> str:
        return "?"


class Dog(Animal):
    def said(self) -> str:
        return self.name + "!"


def told(p: P | None, q: P | None) -> int:
    return 0 if p is None else p.n


def deep(node: Node | None) -> int:
    if node is None:
        return 0
    return node.n + deep(node.left)


def heard(a: Animal, b: Animal | None) -> str:
    return a.said() + ("" if b is None else b.said())


def wide(x: list[int] | P | None) -> str:
    if x is not None and not isinstance(x, P):
        return str(len(x))
    return "p" if x is not None else "none"


def main() -> None:
    p = P(3)
    print(told(p, p), told(None, None), told(P(4), p))
    print(p.n)
    node = Node(1, Node(2))
    print(deep(node), node)
    dog = Dog("rex")
    print(heard(dog, dog), heard(dog, None), dog.name)
    xs = [1, 2]
    maybe: P | None = P(9) if len(xs) > 1 else None
    print(wide(xs), wide(p), wide(maybe), xs, wide(None))
    print(maybe is None)


if __name__ == "__main__":
    main()
