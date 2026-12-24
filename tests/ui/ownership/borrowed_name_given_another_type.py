from __future__ import annotations

from typing import Any


class Shape:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def area(self) -> int:
        return self.n


class Square(Shape):
    def area(self) -> int:
        return self.n * self.n


class Box:
    def __init__(self) -> None:
        self.shapes: list[Shape] = [Shape(3), Square(4)]
        self.square: Square = Square(5)
        self.mixed: list[int | list[int]] = [1, [2, 3]]
        self.plain: list[int] = [7, 8]
        self.table: dict[str, Any] = {"a": [1, 2], "b": {"c": 3}}
        self.names: dict[str, int] = {"d": 4}


def total(box: Box, other: bool) -> None:
    found = box.mixed[1]
    if other:
        found = box.plain
    print(found if isinstance(found, int) else sum(found))


def pick(box: Box, other: bool) -> None:
    shape = box.shapes[0]
    if other:
        shape = box.square
    print(shape.area())


def table(box: Box, other: bool) -> None:
    held = box.table["a"]
    if other:
        held = box.names
    print(held)


def maybe(box: Box, other: bool) -> None:
    found: int | list[int] | None = None
    for item in box.mixed:
        found = item
        if other:
            found = box.plain
        print(found)


def main() -> None:
    box = Box()
    for other in (False, True):
        total(box, other)
        pick(box, other)
        table(box, other)
        maybe(box, other)


if __name__ == "__main__":
    main()
