import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def timed(fn: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("calling", fn.__name__)  # type: ignore
        return fn(*args, **kwargs)

    return wrapper


@timed
def url(base: str, *parts: str, sep: str = "/", **params: str) -> str:
    out = base + sep + sep.join(parts)
    for k, v in params.items():
        out += "&" + k + "=" + v
    return out


@timed
def show(*args: int) -> int:
    return sum(args)


class Box:
    def __init__(self) -> None:
        self.n: int = 2

    @timed
    def scaled(self, *kwargs: int, **args: int) -> list[int]:
        return [self.n * x for x in kwargs] + [len(args)]


def main() -> None:
    print(url("x"))
    print(url("x", "a", "b", sep="-", q="1", page="2"))
    print(show(), show(1, 2))
    more = [4, 5]
    print(show(*more), Box().scaled(1, 2, k=3))
    d = {"q": "z"}
    print(url("y", **d))


if __name__ == "__main__":
    main()
