class Point:
    def __init__(self, x: int) -> None:
        self.x: int = x


def main() -> None:
    p = Point(1)
    match p:
        case Point(1):
            print("one")
        case _:
            print("other")


if __name__ == "__main__":
    main()
