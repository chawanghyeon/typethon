from enum import Enum, auto

class Level(Enum):
    LOW = 1
    HIGH = auto()


def main() -> None:
    print(Level.LOW)


if __name__ == "__main__":
    main()
