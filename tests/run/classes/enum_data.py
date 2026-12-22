from enum import Enum


class Planet(Enum):
    MERCURY = (3.303e23, 2.4397e6)
    EARTH = (5.976e24, 6.37814e6)
    JUPITER = (1.9e27, 7.1492e7)

    def __init__(self, mass: float, radius: float) -> None:
        self.mass = mass
        self.radius = radius

    @property
    def gravity(self) -> float:
        return 6.673e-11 * self.mass / (self.radius * self.radius)

    def heavier_than(self, other: "Planet") -> bool:
        return self.mass > other.mass


class Coin(Enum):
    PENNY = (1, "penny")
    NICKEL = (5, "nickel")
    DIME = (10, "dime")

    def __init__(self, cents: int, label: str) -> None:
        self._value_ = cents
        self.label = label

    def worth(self, count: int) -> int:
        return self.value * count


class Point(Enum):
    ORIGIN = (0, 0)
    UNIT = (1, 1)


class Ratio(Enum):
    HALF = 0.5
    THIRD = 0.25


class Tag(Enum):
    A = (1, "x")
    B = (2, "y")

    @property
    def text(self) -> str:
        return str(self.value)


def total(counts: dict[str, int]) -> int:
    return sum(Coin.NICKEL.worth(n) for n in counts.values())


def main() -> None:
    e = Planet.EARTH
    print(e, e.name, e.mass, e.radius, f"{e.gravity:.2f}", e.value)
    print(repr(Planet.JUPITER), Planet.JUPITER.heavier_than(e), e.heavier_than(Planet.JUPITER))
    print([f"{p.name}:{p.gravity:.1f}" for p in Planet], len(Planet))
    print(Coin.DIME.value, Coin.DIME.label, Coin.PENNY.worth(7), repr(Coin.NICKEL), total({"a": 2, "b": 3}))
    print(Point.UNIT.value, Point.ORIGIN, repr(Point.UNIT), Ratio.HALF.value, repr(Ratio.THIRD))
    print(Tag.A.text, Tag.B.value, Planet["EARTH"] is e, Planet.EARTH in Planet)


if __name__ == "__main__":
    main()
