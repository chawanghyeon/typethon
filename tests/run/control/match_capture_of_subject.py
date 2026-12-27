from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple


class Pair(NamedTuple):
    left: int
    right: int


@dataclass
class Node:
    value: int
    next: Node | None


def shown(given: int | Pair) -> str:
    x: int | Pair = given
    match x:
        case Pair(left=x, right=y):
            return f"{x} and {y}"
        case int():
            return f"only {x}"


def values(start: Node) -> list[int]:
    node = start
    out: list[int] = []
    while True:
        match node:
            case Node(next=Node() as node, value=v):
                out.append(v)
            case _:
                out.append(node.value)
                return out


def index_again(rows: list[tuple[int, int, int]]) -> str:
    i = 1
    match rows[i]:
        case (i, j, k):
            return f"{i} {j} {k}"


def both_indexes(rows: list[list[tuple[int, int, int]]]) -> str:
    i, j = 0, 1
    match rows[i][j]:
        case (i, j, k):
            return f"{i} {j} {k}"


def main() -> None:
    print(shown(Pair(3, 4)), shown(5))
    print(values(Node(1, Node(2, Node(3, None)))))
    print(index_again([(1, 2, 3), (0, 5, 6)]))
    print(both_indexes([[(1, 2, 3), (4, 5, 6)]]))


if __name__ == "__main__":
    main()
