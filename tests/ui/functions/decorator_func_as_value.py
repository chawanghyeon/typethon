import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def sneaky(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print(args)
        return func(*args, **kwargs)

    return wrapper


@sneaky
def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    print(add(1, 2))


if __name__ == "__main__":
    main()
