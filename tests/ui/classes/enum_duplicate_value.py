from enum import Enum, auto

class Level(Enum):
    LOW = 1
    MINIMUM = 1


def main() -> None:
    print(Level.LOW)


if __name__ == "__main__":
    main()
