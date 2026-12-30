from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Node:
    n: int
    note: str | None = None


@dataclass
class Rack:
    a: Node
    b: Node
    c: Node | None = None
    d: Node | None = None


def main() -> None:
    r = Rack(Node(1, "x"), Node(2))
    if r.a.note is not None:
        r.a, r.b = r.b, r.a
        print(len(r.a.note))
    r.c = Node(3, "yy")
    if r.c is not None and r.c.note is not None:
        r.c, r.d = r.d, r.c
        print(len(r.c.note))
        print(r.d.n)
        print(len(r.d.note))


if __name__ == "__main__":
    main()
