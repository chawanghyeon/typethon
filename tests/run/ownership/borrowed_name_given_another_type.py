from __future__ import annotations

import copy
from typing import Any

from typethon import borrow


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
        found = box.plain.copy()
    print(found if isinstance(found, int) else sum(found))


def pick(box: Box, other: bool) -> None:
    shape = box.shapes[0]
    if other:
        shape = copy.deepcopy(box.square)
    print(shape.area())


def table(box: Box, other: bool) -> None:
    held = box.table["a"]
    if other:
        held = box.names.copy()
    print(held)


def maybe(box: Box, other: bool) -> None:
    found: int | list[int] | None = None
    for item in box.mixed:
        found = item
        if other:
            found = box.plain.copy()
        print(found)


def look(env: dict[str, str | set[str]], key: str) -> borrow[str | set[str]]:
    try:
        return env[key]
    except KeyError:
        raise ValueError(key) from None


class Var:
    def __init__(self, value: str) -> None:
        self.value: str = value


def run(items: list[tuple[Var | int, str]], env: dict[str, str | set[str]]) -> None:
    for item in items:
        lhs, op = item
        if isinstance(lhs, Var):
            lhs_value = look(env, lhs.value)
        else:
            lhs_value = op
        if not isinstance(lhs_value, str):
            print("set", op)
            continue
        print(lhs_value, op)


def main() -> None:
    env: dict[str, str | set[str]] = {"sys": "darwin", "extra": {"a"}}
    run([(Var("sys"), "=="), (3, "in"), (Var("extra"), "==")], env)
    box = Box()
    for other in (False, True):
        total(box, other)
        pick(box, other)
        table(box, other)
        maybe(box, other)


if __name__ == "__main__":
    main()
