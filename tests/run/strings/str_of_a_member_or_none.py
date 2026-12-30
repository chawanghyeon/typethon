from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple


class Route(NamedTuple):
    a: int

    def __str__(self) -> str:
        return f"<route {self.a}>"


class Level(Enum):
    LOW = 1

    def __str__(self) -> str:
        return f"<level {self.value}>"


@dataclass
class Box:
    a: int

    def __str__(self) -> str:
        return f"<box {self.a}>"


def routes(n: int) -> Route | None:
    return Route(n) if n else None


def levels(n: int) -> Level | None:
    return Level.LOW if n else None


def boxes(n: int) -> Box | None:
    return Box(n) if n else None


def mixed(n: int) -> Route | int:
    return Route(n) if n else 0


def mixed2(n: int) -> Level | str:
    return Level.LOW if n else "no"


def mixed3(n: int) -> Route | Level | None:
    return Route(n) if n > 1 else Level.LOW if n else None


def main() -> None:
    for n in range(3):
        print(routes(n), levels(n), boxes(n), mixed(n), mixed2(n), mixed3(n))
        print(f"{routes(n)} {levels(n)} {boxes(n)} {mixed(n)} {mixed2(n)} {mixed3(n)}")
        print(str(routes(n)), str(levels(n)), str(boxes(n)), str(mixed(n)), str(mixed2(n)), str(mixed3(n)))
        print(f"{routes(n)!s} {levels(n)!s}", "%s %s" % (routes(n), levels(n)), f"{mixed(n)} {mixed2(n)}")  # noqa: UP031
        print(" ".join(str(x) for x in [routes(n), None]), " ".join(map(str, [levels(n), None])))
        print(repr(routes(n)), repr(levels(n)), [routes(n)], [levels(n)])
        r = routes(n)
        k = levels(n)
        if r is not None and k is not None:
            print(r, k, f"{r} {k}")


if __name__ == "__main__":
    main()
