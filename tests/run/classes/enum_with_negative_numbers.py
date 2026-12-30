from enum import IntEnum


class Bound(IntEnum):
    LOW = -1
    EXACT = 0
    HIGH = 1


def main() -> None:
    print(Bound.LOW, Bound.LOW < Bound.HIGH, Bound(-1), repr(Bound.LOW), int(Bound.LOW), [b.name for b in Bound])


if __name__ == "__main__":
    main()
