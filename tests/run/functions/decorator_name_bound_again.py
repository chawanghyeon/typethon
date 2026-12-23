import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def tagged(tag: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def outer(func: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            print([tag.upper() for tag in ["a", "b"]], tag)
            print(sorted([3, 1, 2], key=lambda tag: -tag), tag)
            return func(*args, **kwargs)

        return wrapper

    return outer


@tagged("t")
def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    print(add(1, 2))


if __name__ == "__main__":
    main()
