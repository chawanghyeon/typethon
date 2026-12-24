from dataclasses import dataclass
from typing import Protocol


class Shape(Protocol):
    def area(self) -> float: ...


@dataclass
class Circle:
    r: float

    def area(self) -> float:
        return 3.0 * self.r * self.r


@dataclass
class Mute:
    name: str


def main() -> None:
    shapes: list[Shape] = [Circle(1.0), Mute("m")]
    print(len(shapes))


if __name__ == "__main__":
    main()
