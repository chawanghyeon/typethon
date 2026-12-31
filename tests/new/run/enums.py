from dataclasses import dataclass
from enum import Enum, IntEnum, StrEnum, auto


class Color(Enum):
    RED = 1
    GREEN = "g"
    BLUE = 3
    CRIMSON = RED

    def warm(self) -> bool:
        return self is Color.RED

    @property
    def low(self) -> str:
        return self.name.lower()


class Level(IntEnum):
    LOW = auto()
    HIGH = 10
    TOP = auto()


class Kind(StrEnum):
    CAT = auto()
    DOG = "hound"

    @staticmethod
    def best() -> "Kind":
        return Kind.DOG


class Unit(Enum):
    METER = (1.0, "m")
    KILO = (1000.0, "km")

    @property
    def factor(self) -> float:
        return self.value[0]

    def __str__(self) -> str:
        return self.value[1]


@dataclass
class Pet:
    kind: Kind
    color: Color = Color.BLUE


def told(c: Color) -> str:
    match c:
        case Color.RED | Color.GREEN:
            return "rg"
        case Color.BLUE:
            return "b"


def maybe(c: Color | None) -> str:
    if c is None:
        return "none"
    if c is Color.RED:
        return "red!"
    return c.name


def main() -> None:
    c = Color.RED
    print(c, repr(c), c.name, c.value, c.low, c.warm(), Color.CRIMSON, Color.GREEN.value)
    print([str(x) for x in Color], list(Color), len(Color), Color(3), Color("g"), Color["BLUE"])
    print(Level.HIGH > Level.LOW, Level.TOP + 1, Level.LOW == 1, f"{Level.HIGH:>4}|{Level.HIGH}", int(Level.TOP))
    print(Kind.CAT, repr(Kind.DOG), Kind.CAT == "cat", Kind.DOG.upper(), "x" + Kind.CAT, Kind.best())
    print(Pet(Kind.DOG), told(Color.GREEN), told(Color.BLUE))
    print(maybe(None), maybe(Color.RED), maybe(Color.GREEN))
    print(Unit.KILO, Unit.KILO.factor, Unit.METER)
    counts: dict[Color, int] = {}
    for one in [Color.RED, Color.BLUE, Color.RED]:
        counts[one] = counts.get(one, 0) + 1
    print(counts, Color.RED in counts, {Kind.CAT: 1}[Kind.CAT])
    for wrong in ("7", "g"):
        try:
            print(Color(wrong))
        except ValueError as err:
            print(err)
    try:
        print(Color["PINK"])
    except KeyError as err:
        print("key", err)
    print(sorted([Level.TOP, Level.LOW, Level.HIGH]), max(Level.LOW, Level.TOP), max((1, 2), (1, 3)))


if __name__ == "__main__":
    main()
