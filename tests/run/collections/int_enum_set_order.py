from enum import Enum, IntEnum


class Level(IntEnum):
    HIGH = 10
    LOW = 1
    MIDDLE = 17


class Size(int, Enum):
    BIG = 6
    SMALL = 2


def main() -> None:
    for level in {Level.HIGH, Level.LOW}:
        print(level)
    print({Level.HIGH, Level.MIDDLE, Level.LOW}, {Size.BIG, Size.SMALL})
    print({(Level.HIGH, 1), (Level.LOW, 2)}, frozenset([Level.HIGH, Level.LOW]))
    seen = set([Level.MIDDLE, Level.HIGH])
    seen.add(Level.LOW)
    print(seen, Level.LOW in seen, {Level.HIGH: 1, Level.LOW: 2})


if __name__ == "__main__":
    main()
