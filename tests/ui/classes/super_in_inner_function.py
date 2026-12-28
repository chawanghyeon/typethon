class Base:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def size(self) -> int:
        return self.n

    def parts(self) -> list[int]:
        return [self.n, self.n + 1]


class Doubled(Base):
    def size(self) -> int:
        def once() -> int:
            return super().size()

        return once() * 2

    def parts(self) -> list[int]:
        return sorted(super().parts(), key=lambda n: n * super().size())


class Summed(Base):
    def size(self) -> int:
        return sum(n for n in super().parts()) + sum(super(Summed, self).size() for _ in range(2))


def main() -> None:
    print(Doubled(4).size(), Doubled(-4).parts(), Summed(3).size())


if __name__ == "__main__":
    main()
