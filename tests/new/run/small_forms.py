from enum import Enum
from typing import Final

TOP: Final = 2**63 - 1
LOW = -(2**63)
names = ["first" + str(1)]


class Color(Enum):
    RED = "red"
    GREEN = "green"
    CRIMSON = "red"


class Tagged:
    def __init__(self, name: str) -> None:
        global names
        self.known: int = len(names)
        self.name: str = name
        names.append(name)
        if name == "stop":
            return None
        self.known = -1


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y


class Base:
    def shown(self) -> str:
        return "base"


class Child(Base):
    def shown(self) -> str:
        return "child"


def near(x: int, y: int, scale: int = 10) -> int:
    return x * scale + y


def pair(n: int) -> tuple[int, int]:
    print("pair", n)
    return n, n + 1


def first(p: tuple[int, int]) -> int:
    if True:
        return p[0]


def asked(c: Color) -> Color:
    print("asked", c.name)
    return c


def main() -> None:
    print(TOP, LOW, (1 << 63) - 1, first((4, 5)))
    print(Color["CRIMSON"], asked(Color.GREEN) in Color, Color.RED not in Color)
    print(Tagged("one").known, Tagged("stop").known, names)
    point = Point(1, 2)
    setattr(point, "x", 7)
    print(point.x, point.y)
    trail = [(1, 2), (3, 4)]
    print(near(*trail[-1]), near(*pair(5), scale=2), near(1, *(2, 3)))
    counts = {}
    for word in ["a", "b", "a"]:
        counts[word] = counts.get(word, 0) + 1
    print(counts)
    table = {}
    table["one"] = Base()
    table["two"] = Child()
    print([held.shown() for held in table.values()])
    later = {}
    later = {"k": 1}
    print(later)
    row: dict[str, int | str] = {"a": 1}
    same: dict[str, str | int] = row
    print(same)


if __name__ == "__main__":
    main()
