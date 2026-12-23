class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Blank(Shape):
    def __init__(self) -> None:
        self.size: int = 0


def show(s: Shape) -> str:
    return s.name


def main() -> None:
    print(Blank().size)
    print(show(Blank()))


if __name__ == "__main__":
    main()
