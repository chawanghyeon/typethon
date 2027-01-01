from enum import IntEnum


class Level(IntEnum):
    LOW = 1


def told(x: int) -> bool:
    return isinstance(x, Level)


def main() -> None:
    print(told(Level.LOW), told(1))


if __name__ == "__main__":
    main()
