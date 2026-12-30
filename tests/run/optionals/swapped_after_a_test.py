from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Node:
    n: int


@dataclass
class Rack:
    a: Node | str | None = None
    b: Node | None = None


def main() -> None:
    r = Rack(None, Node(1))
    x: Node | None = None
    if r.b is not None:
        r.b, x = x, r.b
        print(r, x.n)
    if x is not None:
        x, r.b = r.b, x
        print(x is None, r.b.n)
    y: Node | None = Node(4)
    if y is not None and r.b is not None:
        y, r.b = r.b, y
        print(y.n, r.b.n)
    xs: list[Node | None] = [Node(1), None]
    if y is not None:
        xs[1], y = y, xs[1]
    print(xs, y)
    a: Node | str | None = "text"
    if isinstance(a, str):
        r.a, a = a, r.a
        print(r.a, a)


if __name__ == "__main__":
    main()
