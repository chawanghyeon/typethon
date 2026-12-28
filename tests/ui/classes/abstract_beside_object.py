class Shape(object):
    def __init__(self, name: str) -> None:
        self.name: str = name

    def shown(self) -> str:
        return f"{self.name}: {self.area()}"


class Square(Shape):
    def __init__(self, side: int) -> None:
        super().__init__("square")
        self.side: int = side

    def area(self) -> int:
        return self.side * self.side


class Strip(Shape):
    def __init__(self, length: int) -> None:
        super().__init__("strip")
        self.length: int = length

    def area(self) -> int:
        return self.length


def main() -> None:
    print(Square(3).shown())
    print(Strip(4).shown())


if __name__ == "__main__":
    main()
