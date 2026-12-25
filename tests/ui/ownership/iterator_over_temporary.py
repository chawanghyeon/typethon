import itertools
from collections.abc import Iterator


def halves(xs: list[int]) -> Iterator[int]:
    for x in xs:
        yield x // 2


def main() -> None:
    orders = itertools.permutations(list(range(3)))
    print(next(orders))
    print(next(orders))
    half = halves([4, 6])
    print(next(half), next(orders), next(half))


if __name__ == "__main__":
    main()
