class Shape:
    def area(self):
        raise NotImplementedError

    def doubled(self):
        return self.area() * 2.0

    def described(self) -> str:
        return f"area {self.area():.1f}"


class Square(Shape):
    def __init__(self, side: float) -> None:
        self.side: float = side

    def area(self):
        return self.side * self.side


class Circle(Shape):
    def __init__(self, radius: float) -> None:
        self.radius: float = radius

    def area(self):
        return 3.0 * self.radius * self.radius


class Point(Shape):
    pass


def main() -> None:
    shapes: list[Shape] = [Square(2.0), Circle(1.5)]
    for shape in shapes:
        print(shape.described(), shape.doubled())
    print(sum(shape.area() for shape in shapes))
    try:
        Point().area()
    except NotImplementedError:
        print("no area")


if __name__ == "__main__":
    main()
