from collections.abc import Iterator
from datetime import date


def pairs() -> Iterator[tuple[float, str]]:
    yield 2.5, "two"
    yield 0.5, "half"
    yield 0.5, "a half"


def made(n: int) -> str:
    return "n" * n


def main() -> None:
    ranks = [(3, 1, 7), (1, 9, 2), (1, 2, 5)]
    print(min(ranks)[2], max(ranks))
    rank, name = min([(2, "b"), (1, "z"), (1, "c")])
    print(rank, name)
    print(min(pairs()), max(pairs()), max((made(n), n) for n in range(4)))
    print(min([(date(2024, 5, 1), "may"), (date(2023, 5, 1), "before")]))
    print(min((2, "b"), (1, "z")), max((2, made(2)), (2, made(3))), min((1, 2), (1, 3), (0, 9)))
    print(max([(1, (2, "x")), (1, (2, "y"))]), min([(True, 1), (False, 2)]), max([True, False]), min([b"b", b"a"]))
    none: list[tuple[int, str]] = []
    print(min(none, default=(0, "nothing")), max((p for p in none), default=(0, made(2))))
    for n in range(2):
        try:
            print(max(none) if n else min(p for p in none))
        except ValueError as err:
            print("no items", len(str(err)) > 0)


if __name__ == "__main__":
    main()
