class Shape:
    def __init__(self, name: str) -> None:
        self.name = name

    def title(self) -> str:
        return self.name.upper()


class Square(Shape):
    def __init__(self, side: int) -> None:
        self.side = side

    def area(self) -> int:
        return self.side * self.side


def main() -> None:
    square = Square(3)
    print(square.area())
    print(square.title())


if __name__ == "__main__":
    main()
