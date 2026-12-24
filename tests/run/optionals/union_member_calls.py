from dataclasses import dataclass
from datetime import date, datetime

from typethon import inout


@dataclass
class Circle:
    name: str
    tags: list[str]
    r: int

    def area(self, scale: int) -> int:
        return 3 * self.r * self.r * scale

    def grow(self: inout["Circle"], by: int) -> None:
        self.r += by

    def show(self) -> None:
        print("circle", self.r)


@dataclass
class Square:
    name: str
    tags: list[str]
    side: int

    def area(self, scale: int) -> int:
        return self.side * self.side * scale

    def grow(self: inout["Square"], by: int) -> None:
        self.side += by

    def show(self) -> None:
        print("square", self.side)


class Holder:
    def __init__(self, shape: Circle | Square) -> None:
        self.shape: Circle | Square = Circle(shape.name, [], 1)

    def label(self) -> str:
        return self.shape.name.upper()


def total(shapes: list[Circle | Square]) -> int:
    found = 0
    for s in shapes:
        found += s.area(2)
        s.show()
    return found + sum(s.area(1) for s in shapes)


def main() -> None:
    a: Circle | Square = Square("sq", ["x"], 2) if len("ab") == 2 else Circle("ci", [], 1)
    print(a.name, a.area(len(a.name)))
    a.grow(3)
    a.show()
    a.show() if len(a.tags) + 1 > 1 else print("no")
    for tag in a.tags:
        print(tag, len(a.tags), a.tags[0], "x" in a.tags)
    print(total([Circle("c", ["r"], 1), Square("s", [], 2)]), Holder(a).label())
    days: list[date | datetime] = [date(2024, 1, 2), datetime(2024, 1, 2, 3)]
    print([d.isoformat() for d in days], [d.year for d in days])


if __name__ == "__main__":
    main()
