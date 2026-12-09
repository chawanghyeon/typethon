from enum import Enum, auto

class Level(Enum):
    LOW = 1
    HIGH = 2


def main() -> None:
    print(Level.LOW < Level.HIGH)


if __name__ == "__main__":
    main()
