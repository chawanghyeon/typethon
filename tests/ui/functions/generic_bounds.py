from typing import TypeVar


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square")
        self.side: float = side


class Label:
    def __init__(self, name: str) -> None:
        self.name = name


S = TypeVar("S", bound=Shape)


def side(s: S) -> float:
    return s.side


def name(s: S) -> str:
    return s.name


def main() -> None:
    print(name(Square(1.0)), name(Label("x")))


if __name__ == "__main__":
    main()
