from enum import Enum, auto

class Level(Enum):
    LOW = 1


class Size(Enum):
    LOW = 1


def main() -> None:
    print(Level.LOW is Size.LOW)


if __name__ == "__main__":
    main()
