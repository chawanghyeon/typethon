from __future__ import annotations

from dataclasses import dataclass

from typethon import own


@dataclass
class Leaf:
    tags: list[str]


@dataclass
class Node:
    tags: list[str]
    after: Node | None = None


def f(v: own[Leaf | Node | None], n: int) -> list[str]:
    if v is None:
        v = Node(["new"])
    if isinstance(v, Leaf):
        return ["leaf"]
    v.tags.append(str(n))
    return v.tags


def g(x: int | str | None) -> str:
    if x is None:
        x = 3
    return str(x + 1) if isinstance(x, int) else x.upper()


def main() -> None:
    print(f(None, 1), f(Leaf([]), 2), f(Node(["q"]), 3))
    print(g(None), g("a"), g(4))


if __name__ == "__main__":
    main()
