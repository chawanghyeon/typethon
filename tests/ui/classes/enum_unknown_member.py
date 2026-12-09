from enum import Enum, auto

class Level(Enum):
    LOW = 1


def main() -> None:
    print(Level.MEDIUM)


if __name__ == "__main__":
    main()
