import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def traced(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("enter", func.__name__)  # type: ignore
        return func(*args, **kwargs)

    return wrapper


class Maths:
    @staticmethod
    @traced
    def double(x: int) -> int:
        return x * 2

    @traced
    @staticmethod
    def triple(x: int, extra: int = 0) -> int:
        return x * 3 + extra

    def twice_triple(self, x: int) -> int:
        return Maths.triple(Maths.triple(x))


def main() -> None:
    print(Maths.double(4), Maths.triple(2, extra=1))
    m = Maths()
    print(m.twice_triple(1), m.double(5))


if __name__ == "__main__":
    main()
