class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Rect(Shape):
    def __init__(self, name: str, w: float) -> None:
        super().__init__(name)
        self.w: float = w


class Odd(Rect):
    def __init__(self) -> None:
        self.name = "odd"


def width(s: Shape) -> float:
    if isinstance(s, Rect):
        return s.w
    return 0.0


def main() -> None:
    print(width(Odd()), width(Rect("r", 2.0)))


if __name__ == "__main__":
    main()
