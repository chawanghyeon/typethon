import copy
from dataclasses import dataclass
from typing import Self

from typethon import inout, own


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.moves: int = 0

    def area(self) -> float:
        return 0.0

    def describe(self) -> str:
        return f"{self.name}: {self.area()}"

    def nudge(self: inout[Self]) -> None:
        self.moves += 1


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square")
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


class Circle(Shape):
    def __init__(self, radius: float, tags: own[list[str]]) -> None:
        super().__init__("circle")
        self.radius: float = radius
        self.tags: list[str] = tags

    def area(self) -> float:
        return round(3.14159 * self.radius * self.radius, 2)

    def describe(self) -> str:
        return "round " + super().describe() + " " + ",".join(self.tags)


class Cube(Square):
    def area(self) -> float:
        return super().area() * 6


@dataclass
class Pet:
    name: str

    def sound(self) -> str:
        return "..."


@dataclass
class Dog(Pet):
    tricks: int = 0

    def sound(self) -> str:
        return "woof" * (self.tricks + 1)


def total(shapes: list[Shape]) -> float:
    return sum((s.area() for s in shapes), 0.0)


def rename(shape: inout[Shape], name: str) -> None:
    shape.name = name
    shape.nudge()


def main() -> None:
    shapes: list[Shape] = [Square(2.0), Circle(1.0, ["red"]), Shape("dot"), Cube(1.0)]
    for s in shapes:
        print(s.describe(), s.name)
    print(total(shapes))
    sq = Square(3.0)
    rename(sq, "box")
    print(sq.name, sq.moves, sq.describe(), total([Square(1.5)]))
    shapes[1].nudge()
    shapes[1].name = "disc"
    print(shapes[1].describe(), shapes[1].moves)
    one: Shape = Circle(2.0, [])
    print(one.describe(), one.name)
    pets: list[Pet] = [Pet("cat"), Dog("rex", 1)]
    pets.append(Dog("fido"))
    print(pets, [p.sound() for p in pets])
    print(pets[1] == Dog("rex", 1), pets[0] == Dog("cat"), pets[2] != pets[1])
    clone = copy.deepcopy(pets)
    clone[0].name = "lion"
    print(pets[0], clone[0], clone == pets)
    owner: dict[str, Pet] = {"a": Dog("max", 2)}
    print(owner["a"].sound(), owner)


if __name__ == "__main__":
    main()
