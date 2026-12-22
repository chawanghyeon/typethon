class Point:
    __slots__ = ("x",)

    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y


def main() -> None:
    print(Point(1, 2).x)


if __name__ == "__main__":
    main()
