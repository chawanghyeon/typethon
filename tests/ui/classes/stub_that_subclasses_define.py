class Shape:
    def area(self) -> float: ...

    def describe(self) -> str:
        return f"area {self.area()}"


class Square(Shape):
    def __init__(self, side: float) -> None:
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


def main() -> None:
    print(Square(2.0).describe())


if __name__ == "__main__":
    main()
