from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Self

from typethon import inout


class Shape(ABC):
    @abstractmethod
    def area(self) -> float: ...

    @property
    @abstractmethod
    def label(self) -> str: ...

    @abstractmethod
    def grow(self: inout[Self], by: float) -> None:
        pass

    @abstractmethod
    def note(self) -> str:
        return "shape"

    def describe(self) -> str:
        return f"{self.label}: {self.area()} {self.note()}"


@dataclass
class Rect(Shape):
    w: float
    h: float
    tags: list[str]

    def area(self) -> float:
        return self.w * self.h

    @property
    def label(self) -> str:
        return "rect " + ",".join(self.tags)

    def grow(self: inout[Self], by: float) -> None:
        self.w += by
        self.tags.append("grown")

    def note(self) -> str:
        return super().note() + "/rect"


@dataclass
class Disc(Shape):
    r: float
    name: str

    def area(self) -> float:
        return round(3.0 * self.r * self.r, 1)

    @property
    def label(self) -> str:
        return self.name

    def grow(self: inout[Self], by: float) -> None:
        self.r += by

    def note(self) -> str:
        return "disc"


class Mid(Shape, ABC):
    @abstractmethod
    def sides(self) -> int: ...

    def note(self) -> str:
        return f"{self.sides()} sides"


class Square(Mid):
    def __init__(self, side: float) -> None:
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side

    @property
    def label(self) -> str:
        return "square"

    def grow(self: inout[Self], by: float) -> None:
        self.side += by

    def sides(self) -> int:
        return 4


def total(shapes: list[Shape]) -> float:
    return sum((s.area() for s in shapes), 0.0)


def enlarge(shape: inout[Shape]) -> None:
    shape.grow(1.0)


def main() -> None:
    shapes: list[Shape] = [Rect(2.0, 3.0, ["a"]), Disc(1.0, "disc"), Square(2.0)]
    for s in shapes:
        print(s.describe())
    print(total(shapes))
    for s in shapes:
        enlarge(s)
    print([s.describe() for s in shapes], total(shapes))
    shapes.append(Rect(1.0, 1.0, []))
    print(len(shapes), shapes[3].label)


if __name__ == "__main__":
    main()
