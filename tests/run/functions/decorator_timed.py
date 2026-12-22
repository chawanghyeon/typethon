import functools
import time
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def timed(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        start = time.perf_counter()
        result = func(*args, **kwargs)
        print(func.__name__, time.perf_counter() >= start)  # type: ignore
        return result

    return wrapper


@timed
def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    print(add(1, 2))


if __name__ == "__main__":
    main()
