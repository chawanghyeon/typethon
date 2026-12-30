from collections.abc import Iterator
from itertools import count, takewhile


def ticks() -> Iterator[int]:
    n = 0
    while True:
        yield n
        n += 1


def main() -> None:
    print(list(takewhile(lambda x: x < 5, (i * 2 for i in count()))))
    print(list(takewhile(lambda x: x < 5, (i * n for n, i in enumerate(ticks())))))
    print(list(takewhile(lambda x: x < 5, (i * n for n, i in zip(range(9), ticks(), strict=False)))))


if __name__ == "__main__":
    main()
