class Point:
    def __init__(self, x: int) -> None:
        self.x: int = x

    def __getstate__(self) -> int:
        return self.x

    def __setstate__(self, state: int) -> None:
        self.x = state

    def __eq__(self, other: object) -> bool:
        return True

    def __lshift__(self, by: int) -> int:
        return self.x << by


def main() -> None:
    print(Point(1).x)


if __name__ == "__main__":
    main()
