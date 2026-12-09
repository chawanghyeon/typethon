from enum import Enum, auto

class Level(Enum):
    LOW = 1


def main() -> None:
    level = Level.LOW
    level.value = 2
    print(level)


if __name__ == "__main__":
    main()
