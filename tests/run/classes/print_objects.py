from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: float


@dataclass
class Tag:
    name: str
    on: bool
    at: Point | None
    marks: list[int]


@dataclass
class Empty:
    pass


@dataclass
class Tree:
    label: str
    kids: list[Tree]


def main() -> None:
    p = Point(1, 2.5)
    print(p, [Point(1, 2.5), Point(-3, 0.1)])
    t = Tag("it's", True, Point(1, 2.5), [1, 2])
    print(t)
    print(Tag("q", False, None, []), Empty())
    tree = Tree("root", [Tree("a", []), Tree("b", [Tree("c", [])])])
    print(tree, {"k": Point(0, 1e20)}, (Point(1, 2.5), "x"), t.at)


if __name__ == "__main__":
    main()
