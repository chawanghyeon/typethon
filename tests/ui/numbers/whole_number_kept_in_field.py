class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def shown(self) -> str:
        return f"({self.x}, {self.y})"


def main() -> None:
    first = Point(1, 2.5)
    second = Point(0.5, 4)
    print(first.shown(), second.shown())
    print(first.x, second.y)


if __name__ == "__main__":
    main()
