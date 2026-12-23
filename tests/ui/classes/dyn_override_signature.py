class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def area(self) -> float:
        return 0.0


class Square(Shape):
    def area(self) -> int:
        return 1


def total(shapes: list[Shape]) -> float:
    return sum((s.area() for s in shapes), 0.0)


def main() -> None:
    print(total([Square("sq"), Shape("dot")]))


if __name__ == "__main__":
    main()
