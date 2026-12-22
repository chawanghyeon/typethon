import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def logged(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("call", func.__name__)  # type: ignore
        result = func(*args, **kwargs)
        print("done", func.__name__)  # type: ignore
        return result

    return wrapper


def doubled(func: Callable[[int], int]) -> Callable[[int], int]:
    def wrapper(x: int) -> int:
        return func(x) * 2

    return wrapper


def shouted(func: Callable[..., str]) -> Callable[..., str]:
    @functools.wraps(func)
    def wrapper(*args, **kwargs) -> str:  # noqa: ANN002, ANN003
        return func(*args, **kwargs).upper() + "!"

    return wrapper


@logged
def add(a: int, b: int) -> int:
    return a + b


@logged
def greet(name: str, punctuation: str = ".") -> str:
    return "hello " + name + punctuation


@logged
def total(values: list[int]) -> int:
    result = 0
    for v in values:
        result += v
    return result


@doubled
def inc(x: int) -> int:
    return x + 1


@shouted
def say(word: str) -> str:
    return word


@logged
@doubled
def stacked(x: int) -> int:
    return x * 10


def main() -> None:
    print(add(1, 2))
    print(greet("ann"), greet("bob", punctuation="?"))
    print(total([1, 2, 3]))
    print(inc(4), say("hi"))
    print(stacked(3))


if __name__ == "__main__":
    main()
