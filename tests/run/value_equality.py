from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: float


@dataclass
class Node:
    name: str
    kids: list[Node]
    at: Point | None


def find(xs: list[int], v: int) -> int | None:
    for x in xs:
        if x == v:
            return x
    return None


def main() -> None:
    p = Point(1, 2.5)
    print(p == Point(1, 2.5), p != Point(1, 2.5), p == Point(2, 2.5), [Point(1, 2.5)] == [Point(1, 2.5)])
    a = Node("a", [Node("b", [], None)], Point(0, 0.0))
    b = Node("a", [Node("b", [], None)], Point(0, 0.0))
    c = Node("a", [Node("b", [], Point(1, 1.0))], Point(0, 0.0))
    print(a == b, a == c, a.kids == c.kids, a.at == b.at)
    d = {"x": [1], "y": [2, 3]}
    e = {"y": [2, 3], "x": [1]}
    print(d == e, d != e, d == {"x": [1]}, {1: True} == {1: False})
    print(find([1, 2], 2) == find([2], 2), find([1], 5) == find([], 5), find([1], 1) != find([], 1))
    big = 1e308 * 10.0
    print(Point(0, big - big) == Point(0, big - big), (p, "x") == (Point(1, 2.5), "x"))


if __name__ == "__main__":
    main()
