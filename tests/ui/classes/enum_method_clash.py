from enum import Enum


class Level(Enum):
    LOW = 1
    HIGH = 2

    def LOW(self) -> int:
        return 0


def main() -> None:
    print(Level.HIGH)


if __name__ == "__main__":
    main()
