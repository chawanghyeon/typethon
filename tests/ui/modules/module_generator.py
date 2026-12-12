from collections.abc import Iterator


def countdown(n: int) -> Iterator[int]:
    while n > 0:
        yield n
        n -= 1


def total(n: int) -> int:
    return sum(x for x in countdown(n))
