from dataclasses import dataclass, field
from typing import Self

from typethon import inout, own


class Noisy:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __del__(self) -> None:
        print("gone", self.n)


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def area(self) -> int:
        return 0


class Square(Shape):
    def __init__(self, side: int) -> None:
        super().__init__("square")
        self.side: int = side

    def area(self) -> int:
        return self.side * self.side


@dataclass
class Store:
    rows: list[dict[str, int]] = field(default_factory=list)

    def remove(self: inout[Self], n: int) -> int:
        before = len(self.rows)
        self.rows = [row for row in self.rows if row["n"] != n]
        return before - len(self.rows)


def made(count: int) -> list[dict[str, int]]:
    return [{"n": n} for n in range(count)]


def checked(row: dict[str, int]) -> bool:
    if row["n"] == 2:
        raise ValueError("two")
    return row["n"] > 0


def only_odd(rows: own[list[dict[str, int]]]) -> list[dict[str, int]]:
    rows = [row for row in rows if row["n"] % 2]
    rows[0]["n"] = 100
    return rows


def raised() -> None:
    rows = made(4)
    try:
        rows = [row for row in rows if checked(row)]
    except ValueError as e:
        print(e, rows)


def noisy() -> None:
    items = [Noisy(n) for n in range(4)]
    items = [item for item in items if item.n % 2 == 0]
    print("kept", [item.n for item in items])


def shapes() -> None:
    held: list[Shape] = [Shape("none"), Square(2), Square(3)]
    held = [shape for shape in held if shape.area() if shape.name == "square"]
    print([shape.area() for shape in held])


def in_branches(limit: int | None) -> None:
    rows, seen = made(5), 0
    if limit is not None:
        rows = [row for row in rows if row["n"] < limit and len(rows) == 5]
    for n in range(2):
        rows = [row for row in rows if row["n"] != n]
        seen += len(rows)
    rows.append({"n": 9})
    print(rows, seen)


def main() -> None:
    store = Store(made(3))
    print(store.remove(1), store.remove(7), store)
    print(only_odd(made(6)))
    raised()
    noisy()
    shapes()
    in_branches(3)
    in_branches(None)
    rows = made(2)
    rows = [row for row in rows if row["n"] > 5]
    print(rows)


if __name__ == "__main__":
    main()
