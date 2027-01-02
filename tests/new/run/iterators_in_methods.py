from collections.abc import Iterable, Iterator


def ones() -> Iterator[int]:
    for n in range(4):
        yield n


def first(xs: Iterable[int]) -> int:
    for x in xs:
        return x
    return -1


class Base:
    def run(self, xs: Iterable[int]) -> int:
        return first(xs)


class Child(Base):
    def run(self, xs: Iterable[int]) -> int:
        return sum(xs)


def use(b: Base) -> int:
    return b.run([1, 2])


TOTAL = first(n * 2 for n in [4, 5])


def main() -> None:
    it = ones()
    print(first(it), TOTAL, use(Child()), use(Base()), Child().run(ones()))


if __name__ == "__main__":
    main()
    print(first(x for x in [3]))
