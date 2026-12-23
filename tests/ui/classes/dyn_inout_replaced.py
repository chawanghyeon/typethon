from typethon import inout


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Square(Shape):
    def __init__(self) -> None:
        super().__init__("square")


def reset(s: inout[Shape]) -> None:
    s = Shape("new")


def main() -> None:
    sq = Square()
    reset(sq)
    print(sq.name)


if __name__ == "__main__":
    main()
