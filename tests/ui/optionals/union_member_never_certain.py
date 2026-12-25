class Shape:
    def __init__(self, size: int) -> None:
        self.size = size


class Circle(Shape):
    pass


def number(value: float | str) -> bool:
    return isinstance(value, (int, str))


def round_or_text(value: Shape | str) -> bool:
    return isinstance(value, (Circle, str))


def main() -> None:
    print(number(1.5), number("a"))
    print(round_or_text(Shape(1)), round_or_text(Circle(2)), round_or_text("a"))


if __name__ == "__main__":
    main()
