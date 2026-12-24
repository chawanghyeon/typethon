class Shape(object):  # noqa: UP004
    def __init__(self, sides: int) -> None:
        self.sides: int = sides

    def name(self) -> str:
        return f"{self.sides} sides"


class Named(Shape, object):  # noqa: UP004
    def __init__(self, sides: int, word: str) -> None:
        super().__init__(sides)
        self.word: str = word

    def name(self) -> str:
        return self.word


def main() -> None:
    print(Shape(3).name(), Named(4, "square").name())


if __name__ == "__main__":
    main()
