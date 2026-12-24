class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y


def moved(p: Point) -> int:
    return getattr(p, "x") + getattr(p, "y")


def main() -> None:
    p = Point(1, 2)
    setattr(p, "x", 5)
    print(moved(p), getattr(p, "x"))


if __name__ == "__main__":
    main()
