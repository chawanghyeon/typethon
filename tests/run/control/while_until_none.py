class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n


def one(given: Box | None) -> None:
    b = given
    while b:
        b = None
    print("end")


def two() -> None:
    b: Box | None = Box(1)
    while b is not None:
        b = None
    print("end")


def three() -> None:
    b: Box | None = Box(1)
    while b:
        print("x")
        b = None
    print("end")


def main() -> None:
    one(Box(1))
    two()
    three()


if __name__ == "__main__":
    main()
