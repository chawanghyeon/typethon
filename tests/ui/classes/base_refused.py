class Base:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __hash__(self) -> int:
        return self.n


class Middle(Base):
    def twice(self) -> int:
        return self.n * 2


class Last(Middle):
    def thrice(self) -> int:
        return self.n * 3


class Alone(Missing):
    pass


def main() -> None:
    print(Last(1).thrice(), Middle(2).twice())


if __name__ == "__main__":
    main()
