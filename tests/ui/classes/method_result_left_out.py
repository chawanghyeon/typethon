from abc import ABC, abstractmethod
from typing import Self

from typethon import inout


class Shape(ABC):
    @abstractmethod
    def area(self): ...


class Square(Shape):
    def __init__(self, side: float) -> None:
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


class Strip(Shape):
    def __init__(self, length: float) -> None:
        self.length: float = length

    def area(self) -> float:
        return self.length


class Job:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self):
        return self.name

    def __exit__(self, *args: object) -> None:
        print("done")


class Countdown:
    def __init__(self, start: int) -> None:
        self.left: int = start

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]):
        if self.left == 0:
            raise StopIteration
        value = self.left
        self.left -= 1
        return value


def main() -> None:
    shapes: list[Shape] = [Square(2.0), Strip(1.5)]
    print(sum(shape.area() for shape in shapes))
    with Job("load") as name:
        print(name)
    for left in Countdown(3):
        print(left)


if __name__ == "__main__":
    main()
