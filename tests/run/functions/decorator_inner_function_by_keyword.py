import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def told(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        def shown(text: str, size: int = 1) -> str:
            return f"<{text * size}>"

        print(shown(text="call", size=2), shown("plain"))
        return func(*args, **kwargs)

    return wrapper


@told
def cell(text: str, width: int) -> str:
    return text.center(width, ".")


@told
def area(size: int) -> int:
    return size * size


def main() -> None:
    print(cell("ab", 6))
    print(cell("ab", width=4))
    print(area(size=3))


if __name__ == "__main__":
    main()
