from collections.abc import Iterable, Iterator, Sequence


def ones() -> Iterator[int]:
    yield 1


def longest(xs: Sequence[int]) -> int:
    return len(xs)


class Base:
    def run(self, xs: Iterable[int]) -> int:
        return sum(xs)


class Child(Base):
    def run(self, xs: Iterable[int]) -> int:
        return 0


def use(base: Base) -> int:
    return base.run(ones())


def main() -> None:
    print(longest(ones()), use(Child()))


if __name__ == "__main__":
    main()
