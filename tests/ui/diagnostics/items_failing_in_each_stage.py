import json
from dataclasses import dataclass
from enum import Enum
from functools import total_ordering


LIMIT: int = "ten"


@total_ordering
class Version:
    def __init__(self, major: int) -> None:
        self.major: int = major


class Level(Enum):
    LOW = 1
    HIGH = [2]


@dataclass
class Point:
    x: Missing


def compares(a: Version, b: Version) -> bool:
    return a > b


def encodes() -> str:
    return json.JSONEncoder().encode(1)


def capped(n: int) -> int:
    return min(n, LIMIT)


def shown(level: Level) -> str:
    return level.name


def moved(p: Point) -> int:
    return p.x


def typed() -> int:
    return "a"


def main() -> None:
    print(typed())


if __name__ == "__main__":
    main()
