class Point:
    def __init__(self, x: int) -> None:
        self.x: int = x


def read(p: Point, name: str) -> int:
    if hasattr(p, name):
        return getattr(p, name)
    setattr(p, name, 1)
    print(dir(p))
    exit(1)


def main() -> None:
    print(read(Point(1), "x"))
    quit()


if __name__ == "__main__":
    main()
