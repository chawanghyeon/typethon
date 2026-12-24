from dataclasses import dataclass
from typing import Protocol


class Shape(Protocol):
    def area(self) -> float: ...


@dataclass
class Circle:
    r: float

    def area(self) -> float:
        return self.r


def count(found: list[Circle]) -> int:
    return len([c for c in found if isinstance(c, Shape)])


def main() -> None:
    print(count([Circle(1.0)]))


if __name__ == "__main__":
    main()
