class Base:
    SIZE = 4

    def __init__(self) -> None:
        self.n = self.SIZE


class Mid(Base):
    SIZE = 8

    def __init__(self) -> None:
        super().__init__()
        self.m = 1


def main() -> None:
    print(Base().n, Mid().n, Mid.SIZE)


if __name__ == "__main__":
    main()
