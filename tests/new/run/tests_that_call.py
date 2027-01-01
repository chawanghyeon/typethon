class Box:
    def __init__(self, held: int) -> None:
        self.held: int = held


def made(n: int) -> Box | None:
    print("make", n)
    return Box(n) if n else None


def main() -> None:
    print(made(0) is None, made(1) is not None)
    if isinstance(made(1), Box):
        print("a box")
    if made(0) is None and isinstance(made(2), Box):
        print("both")


if __name__ == "__main__":
    main()
