import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def repeated(times: int) -> Callable[[Callable[P, R]], Callable[P, list[R]]]:
    def outer(func: Callable[P, R]) -> Callable[P, list[R]]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> list[R]:
            out = [func(*args, **kwargs) for n in range(times)]
            words = sorted(["bb", "a"], key=lambda text: -len(text))
            print(words, [n * times for n in range(times)], {text: times for text in words})
            return out

        return wrapper

    return outer


@repeated(2)
def echo(n: int, text: str) -> str:
    return text * n


def main() -> None:
    print(echo(3, "ab"))
    print(echo(n=1, text="z"))


if __name__ == "__main__":
    main()
