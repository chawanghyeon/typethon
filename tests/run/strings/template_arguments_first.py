from datetime import date
from enum import Enum

from typethon import own


class Named:
    def __init__(self, name: str, sizes: own[list[int]]) -> None:
        self.name: str = name
        self.sizes: list[int] = sizes

    def __str__(self) -> str:
        print("str", self.name)
        return self.name

    def __repr__(self) -> str:
        print("repr", self.name)
        return f"<{self.name}>"


class Level(Enum):
    LOW = "low"
    HIGH = "high"

    def __str__(self) -> str:
        print("level", self.value)
        return self.value


def made(name: str) -> Named:
    print("made", name)
    return Named(name, [len(name), 7])


def count(n: int) -> int:
    print("count", n)
    return n


def day(year: int) -> date:
    print("day", year)
    return date(year, 2, 3)


def level() -> Level:
    print("picked")
    return Level.HIGH


def main() -> None:
    print("{} {}".format(made("a"), made("b")))
    print("{!r} {:>4} {}".format(made("c"), count(1), made("d")))
    print("%s %d %s" % (made("e"), count(2), made("f")))
    print("{0.name} {1} {2.sizes[1]}".format(made("g"), count(3), made("h")))
    print("{:%Y-%m} {} {}".format(day(2024), made("i"), count(4)))
    print("{} {}".format(level(), count(5)))
    held, low = made("j"), Level.LOW
    print("{}-{}-{}".format(held, low, count(6)))
    print("%s|%r|%s" % (held, held, made("k")))
    print("{} {}".format([1, 2], count(7)))
    try:
        print("{0[4]} {1}".format([1, 2], count(8)))
    except IndexError as e:
        print("index", e)
    print(f"{made('l')} {count(9)}")


if __name__ == "__main__":
    main()
