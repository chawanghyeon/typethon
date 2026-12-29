class Part:
    def __init__(self, whole, size: int) -> None:
        self.size: int = size
        print(whole.total)


class Whole:
    def __init__(self) -> None:
        self.total: int = 2
        self.part: Part = Part(self, 3)

    def grow(self, more) -> None:
        print(self.total + more, self.part.size)


def main() -> None:
    Whole().grow(4)


if __name__ == "__main__":
    main()
