from dataclasses import dataclass
from typing import TypeVar


@dataclass
class Shape:
    side: int

    def area(self) -> int:
        return self.side * self.side


@dataclass
class Tile(Shape):
    colour: str = "red"


S = TypeVar("T", bound=Shape)


def total(shapes: list[S]) -> int:
    return sum([s.area() for s in shapes])


def main() -> None:
    print(total([Tile(2), Tile(3)]))


if __name__ == "__main__":
    main()
