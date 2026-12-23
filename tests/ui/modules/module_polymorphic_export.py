class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Square(Shape):
    def __init__(self) -> None:
        super().__init__("square")


def names(shapes: list[Shape]) -> list[str]:
    return [s.name for s in shapes]
