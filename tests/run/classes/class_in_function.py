from abc import ABC, abstractmethod
from enum import Enum
from typing import NamedTuple


class Shape(ABC):
    @abstractmethod
    def area(self) -> float: ...


SCALE = 2


def total(sides: list[int]) -> float:
    class Square(Shape):
        """A square."""

        name = "square"

        def __init__(self, side: int) -> None:
            self.side: int = side

        def area(self) -> float:
            return float(self.side * self.side * SCALE)

        def bigger(self) -> "Square":
            return Square(self.side + 1)

    class Kind(Enum):
        SMALL = 1
        LARGE = 2

    class Pair(NamedTuple):
        kind: Kind
        area: float

    pairs = [Pair(Kind.SMALL if s < 3 else Kind.LARGE, Square(s).bigger().area()) for s in sides]
    print(pairs, Square.name)
    return sum((p.area for p in pairs), 0.0)


def attempt(n: int) -> str:
    class TooLarge(Exception):
        pass

    try:
        if n > 3:
            raise TooLarge(f"{n} is too large")
    except TooLarge as e:
        return f"{type(e).__name__}: {e}"
    return "ok"


def attempt_again() -> str:
    class TooLarge(ValueError):
        def twin(self) -> "TooLarge":
            return TooLarge("twin")

    return repr(TooLarge("again")) + type(TooLarge("x")).__name__


def main() -> None:
    print(attempt_again())
    print(total([1, 2, 3]))
    print(attempt(2), attempt(5))


if __name__ == "__main__":
    main()
