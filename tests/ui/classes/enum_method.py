from enum import Enum


class Level(Enum):
    LOW = 1
    HIGH = 2

    @classmethod
    def _missing_(cls, value: int) -> "Level":
        return Level.LOW


def main() -> None:
    print(Level(5))


if __name__ == "__main__":
    main()
