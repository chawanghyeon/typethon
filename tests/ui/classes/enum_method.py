from enum import Enum, auto

class Level(Enum):
    LOW = 1

    def label(self) -> str:
        return "low"


def main() -> None:
    print(Level.LOW)


if __name__ == "__main__":
    main()
