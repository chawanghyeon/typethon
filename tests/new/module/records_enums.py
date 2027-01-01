from enum import Enum, Flag, IntEnum, StrEnum
from typing import NamedTuple

import tinypkg


class Color(Enum):
    RED = 1
    GREEN = "g"

    def shown(self) -> str:
        return f"{self.name}={self.value}"


class Level(IntEnum):
    LOW = 1
    HIGH = 5


class Kind(StrEnum):
    A = "a"
    B = "b"


class Can(Flag):
    READ = 1
    WRITE = 2


class Spot(NamedTuple):
    x: int
    color: Color
    note: str = "none"


def turned(color: Color) -> Color:
    return Color.GREEN if color == Color.RED else Color.RED


def raised(level: Level) -> int:
    return level + 1


def kinds(all: list[Kind]) -> dict[Kind, int]:
    return {one: all.count(one) for one in all}


def both(can: Can) -> Can:
    return can | Can.WRITE


def moved(spot: Spot, by: int = 1) -> Spot:
    return spot._replace(x=spot.x + by)


def maybe(spot: Spot | None) -> Color | None:
    return None if spot is None else spot.color


def given() -> None:
    print(tinypkg.apply(repr, [Spot(1, Color.RED)]))
    print(tinypkg.apply(str, [Color.RED]), tinypkg.apply(repr, [[Level.LOW, Level.HIGH]]))


class Planet(Enum):
    EARTH = (5.9, "blue")
    MARS = (0.6, "red")
    HOME = EARTH

    @property
    def tint(self) -> str:
        return self.value[1]

    @classmethod
    def first(cls) -> "Planet":
        return cls.EARTH


class Box(NamedTuple):
    spots: list[Spot]
    names: dict[str, Kind]

    def size(self) -> int:
        return len(self.spots)

    @property
    def far(self) -> int:
        return max(spot.x for spot in self.spots)

    def __str__(self) -> str:
        return f"box of {self.size()}"


def boxed(count: int) -> Box:
    return Box([Spot(n, Color.GREEN) for n in range(count)], {"a": Kind.A})


def either(of: Color | Kind | Spot | int) -> str:
    match of:
        case Color():
            return f"color {of.name}"
        case Kind():
            return f"kind {of.name}"
        case Spot(x, _, _):
            return f"spot {x}"
        case _:
            return f"int {of}"
