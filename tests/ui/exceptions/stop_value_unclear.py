from collections.abc import Generator, Iterator


def tick(n: int) -> Generator[int, None, int]:
    yield n
    return n


def plain(n: int) -> Iterator[int]:
    yield n


def first(n: int) -> int:
    return n


def two() -> None:
    a, b = 1, 2
    left = tick(a)
    right = tick(b)
    try:
        print(next(left), next(right))
    except StopIteration as stop:
        print(stop.value)


def calls() -> None:
    it = tick(1)
    try:
        print(first(next(it)))
    except StopIteration as stop:
        print(stop.value)


def without_result() -> None:
    it = plain(1)
    try:
        print(next(it))
    except StopIteration as stop:
        print(stop.value)


def main() -> None:
    pass


if __name__ == "__main__":
    main()
