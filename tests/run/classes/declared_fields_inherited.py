class Shape:
    sides: int
    name: str

    def __init__(self, sides: int, name: str) -> None:
        self.sides = sides
        self.name = name

    def shown(self) -> str:
        return f"{self.name} {self.sides}"


class Square(Shape):
    pass


class Named(Shape):
    def shown(self) -> str:
        return self.name.upper()


def main() -> None:
    shapes: list[Shape] = [Shape(3, "a"), Square(4, "b"), Named(5, "c")]
    print([s.shown() for s in shapes])


if __name__ == "__main__":
    main()
