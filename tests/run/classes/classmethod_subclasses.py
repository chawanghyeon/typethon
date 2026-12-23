from typing import Self


class Shape:
    SIDES = 0

    def __init__(self, name: str) -> None:
        self.name: str = name

    @classmethod
    def create(cls, name: str) -> Self:
        return cls(name)

    @classmethod
    def sides_text(cls) -> str:
        return f"{cls.SIDES} sides, {cls.extra()}"

    @classmethod
    def extra(cls) -> str:
        return "plain"

    def label(self) -> str:
        return f"{self.name}:{self.SIDES}"


class Triangle(Shape):
    SIDES = 3

    @classmethod
    def extra(cls) -> str:
        return "pointy"


class Square(Shape):
    SIDES = 4


def main() -> None:
    print(Shape.create("s").label(), Triangle.create("t").label(), Square.create("q").label())
    print(Shape.sides_text(), Triangle.sides_text(), Square.sides_text())


if __name__ == "__main__":
    main()
