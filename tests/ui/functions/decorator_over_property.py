import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def traced(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return func(*args, **kwargs)

    return wrapper


class Box:
    def __init__(self) -> None:
        self.side = 2

    @traced
    @property
    def area(self) -> int:
        return self.side * self.side

    @traced
    @classmethod
    def unit(cls) -> int:
        return 1


def main() -> None:
    print(Box().area, Box.unit())


if __name__ == "__main__":
    main()
