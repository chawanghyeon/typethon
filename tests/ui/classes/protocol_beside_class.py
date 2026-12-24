from dataclasses import dataclass
from typing import Protocol


class Shape(Protocol):
    def area(self) -> float: ...


@dataclass
class Circle:
    r: float

    def area(self) -> float:
        return self.r


def area_of(s: Circle | Shape) -> float:
    return s.area()


def main() -> None:
    print(area_of(Circle(1.0)))


if __name__ == "__main__":
    main()
