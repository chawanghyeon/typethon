class Box:
    def __init__(self, held: int) -> None:
        self.held: int = held


def made(n: int) -> Box:
    print("make", n)
    return Box(n)


def main() -> None:
    print(print("a") is None, print("b") is not None)
    if isinstance(made(1), Box):
        print("a box")
    if print("c") is None and isinstance(made(2), Box):
        print("both")


if __name__ == "__main__":
    main()
