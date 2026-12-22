import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")
LIMIT = 4


def retry(times: int) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            for attempt in range(times - 1):
                try:
                    return func(*args, **kwargs)
                except ValueError as e:
                    print("retry", attempt, e)
            return func(*args, **kwargs)

        return wrapper

    return decorator


def tagged(tag: str, width: int = 3) -> Callable[[Callable[P, str]], Callable[P, str]]:
    def decorator(func: Callable[P, str]) -> Callable[P, str]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> str:
            text = func(*args, **kwargs)
            return tag * width + text

        return wrapper

    return decorator


def counted(func: Callable[P, R]) -> Callable[P, R]:
    calls = 0

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        nonlocal calls
        calls += 1
        print(func.__name__, "call", calls)  # type: ignore
        return func(*args, **kwargs)

    return wrapper


@retry(times=3)
def parse(text: str) -> int:
    if not text.isdigit():
        raise ValueError("bad " + text)
    return int(text)


@retry(LIMIT)
def first(items: list[int]) -> int:
    return items[0]


@tagged("*")
def label(name: str) -> str:
    return name


@tagged(tag="-", width=2)
def title(name: str, suffix: str = "") -> str:
    return name + suffix


@counted
def square(x: int) -> int:
    return x * x


@counted
def cube(x: int) -> int:
    return x * x * x


@tagged("#")
@counted
def both(x: int) -> str:
    return str(x)


def main() -> None:
    print(parse("12"))
    try:
        print(parse("x"))
    except ValueError as e:
        print("failed", e)
    print(first([7, 8]))
    print(label("a"), title("b", suffix="c"))
    print(square(2), square(3), cube(2), square(4))
    print(both(1), both(2))


if __name__ == "__main__":
    main()
