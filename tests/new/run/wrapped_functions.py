import functools
from collections.abc import Callable
from functools import wraps

from typethon import own


def loud(f: own[Callable[[int], int]]) -> Callable[[int], int]:
    @wraps(f)
    def inner(n: int) -> int:
        print("before", n)
        return f(n)

    return inner


def twice(f: own[Callable[[int], int]]) -> Callable[[int], int]:
    @functools.wraps(f)
    def inner(n: int) -> int:
        return f(f(n))

    return inner


@loud
def doubled(n: int) -> int:
    return n * 2


@twice
@loud
def more(n: int) -> int:
    return n + 1


def main() -> None:
    print(doubled(4), more(1))


if __name__ == "__main__":
    main()
