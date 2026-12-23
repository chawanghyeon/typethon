from typing import Self


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    @classmethod
    def named(cls, name: str) -> Self:
        return cls(name)


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square")
        self.side: float = side


def main() -> None:
    print(Shape.named("blob").name, Square(2.0).side)
    print(Square.named("box").name)


if __name__ == "__main__":
    main()
