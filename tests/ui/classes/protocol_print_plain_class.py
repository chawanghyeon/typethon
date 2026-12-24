from dataclasses import dataclass
from typing import Protocol


class Shape(Protocol):
    def area(self) -> float: ...


@dataclass
class Circle:
    r: float

    def area(self) -> float:
        return self.r


class Dot:
    def area(self) -> float:
        return 0.0


def main() -> None:
    shapes: list[Shape] = [Circle(1.0), Dot()]
    print(shapes)


if __name__ == "__main__":
    main()
