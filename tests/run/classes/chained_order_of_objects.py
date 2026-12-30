from dataclasses import dataclass
from fractions import Fraction
from functools import total_ordering


@dataclass(order=True)
class Size:
    n: int
    unit: str = "mm"


@total_ordering
class Level:  # noqa: PLW1641
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Level):
            return NotImplemented
        return self.n == other.n

    def __lt__(self, other: "Level") -> bool:
        print("lt", self.n, other.n)
        return self.n < other.n


class Band:
    def __init__(self, low: Fraction, high: Fraction) -> None:
        self.low: Fraction = low
        self.high: Fraction = high

    def holds(self, value: Fraction) -> bool:
        return self.low <= value <= self.high


def level(n: int) -> Level:
    print("made", n)
    return Level(n)


def third(x: float) -> bool:
    return not 0 < Fraction(x).limit_denominator(10) < 1


def main() -> None:
    band = Band(Fraction(1, 3), Fraction(5, 2))
    print([band.holds(Fraction(n, 4)) for n in range(0, 12, 2)])
    print(third(0.5), third(1.5), 0 < Fraction(1, 2) < 1 < Fraction(3, 2), 1 < Fraction(1, 2) < Fraction(1, 9))
    sizes = [Size(3), Size(1), Size(2, "cm")]
    print(sizes[1] < sizes[2] < sizes[0], Size(1) <= sizes[1] == Size(1) != sizes[0], Size(5) < Size(4) < Size(9))
    print(level(1) < level(2) < level(3), level(4) < level(2) < level(3))
    print(level(1) == level(1) == level(2))
    if Level(1) < Level(2) <= Level(2):
        print("in order")
    print([n for n in range(5) if Level(1) < Level(n) < Level(4)])


if __name__ == "__main__":
    main()
