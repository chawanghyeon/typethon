from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def seen(xs: list[int]) -> Iterator[int]:
    yield len(xs)
    print(len(xs))


def main() -> None:
    xs = [1]
    with seen(xs) as n:
        xs.append(n)


if __name__ == "__main__":
    main()
