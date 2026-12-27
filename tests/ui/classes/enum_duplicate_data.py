from enum import Enum


class Shape(Enum):
    SQUARE = (4, "four")
    CIRCLE = (0, "none")
    TILE = (4, "four")

    def __init__(self, corners: int, word: str) -> None:
        self.corners = corners
        self.word = word


class Rate(Enum):
    LOW = 0.5
    HALF = 0.5


def main() -> None:
    print([s.name for s in Shape], len(Shape), Rate.HALF)


if __name__ == "__main__":
    main()
