from collections.abc import Callable
from typing import ParamSpec, TypeVar

from typethon import own

P = ParamSpec("P")
R = TypeVar("R")


def timed(func: own[Callable[P, R]]) -> Callable[P, R]:
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print(args)
        return func(*args, **kwargs)

    return wrapper


@timed
def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    print(add(1, 2))


if __name__ == "__main__":
    main()
