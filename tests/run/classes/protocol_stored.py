from dataclasses import dataclass, field
from typing import Protocol, Self

from typethon import inout


class Shape(Protocol):
    def area(self) -> float: ...

    def grow(self: inout[Self], by: float) -> None: ...

    @property
    def label(self) -> str: ...


@dataclass
class Circle:
    r: float

    def area(self) -> float:
        return 3.0 * self.r * self.r

    def grow(self: inout[Self], by: float) -> None:
        self.r += by

    @property
    def label(self) -> str:
        return "circle"


@dataclass
class Square:
    side: float
    note: str = "plain"

    def area(self) -> float:
        return self.side * self.side

    def grow(self: inout[Self], by: float) -> None:
        self.side += by * 2.0

    @property
    def label(self) -> str:
        return self.note + " square"


@dataclass
class Scene:
    best: Shape
    spare: Shape | None
    shapes: list[Shape] = field(default_factory=list)


def make(kind: str, size: float) -> Shape:
    if kind == "circle":
        return Circle(size)
    if kind == "square":
        return Square(size)
    raise ValueError(f"no shape {kind}")


def total(shapes: list[Shape]) -> float:
    return sum((s.area() for s in shapes), 0.0)


def describe(s: Shape) -> str:
    return f"{s.label} {s.area()}"


def main() -> None:
    shapes: list[Shape] = [Circle(1.0), Square(2.0, "big")]
    shapes.append(make("circle", 0.5))
    print(shapes, total(shapes), len(shapes))
    for s in shapes:
        print(s.label, s.area(), describe(s))
    for i in range(len(shapes)):
        shapes[i].grow(1.0)
    print([s.area() for s in shapes])
    named: dict[str, Shape] = {"a": Circle(1.0)}
    named["b"] = Square(3.0)
    for name, held in named.items():
        print(name, held.label, held)
    one: Shape = Square(1.0)
    print(one, one.area())
    one = make("circle", 2.0)
    print(one, describe(one), describe(Square(4.0)))
    scene = Scene(Circle(2.0), None)
    print(scene)
    scene.spare = Square(1.0)
    scene.best = Square(5.0, "new")
    scene.shapes.append(Circle(1.0))
    if scene.spare is not None:
        print(scene.spare.area())
    print(scene.best.label, scene)
    empty: list[Shape] = []
    print(empty, total(empty))
    try:
        print(make("star", 1.0))
    except ValueError as e:
        print("ValueError", e)
    try:
        print(shapes[9].area())
    except IndexError as e:
        print("IndexError", e)
    try:
        print(named["zz"].area())
    except KeyError as e:
        print("KeyError", e)


if __name__ == "__main__":
    main()
