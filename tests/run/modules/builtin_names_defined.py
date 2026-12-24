import functools
from collections.abc import Callable
from dataclasses import dataclass
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def format(value: int, width: int = 4) -> str:
    return str(value).rjust(width, ".")


@dataclass
class filter:
    name: str

    def format(self) -> str:
        return f"<{self.name}>"

    def matches(self, text: str) -> bool:
        return self.name in text


hash = [1, 2, 3]
abs: int = 7


def sum(items: list[int]) -> int:
    total = 100
    for item in items:
        total += item
    return total


def noted(function: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(function)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("calls", function.__name__, "now")  # type: ignore
        return function(*args, **kwargs)

    return wrapper


@noted
def round(value: int) -> int:
    return value // 10 * 10


def picked(items: list[filter], other: "filter | None" = None) -> list[filter]:
    kept = [filter(item.name + "!") for item in items]
    if other is not None:
        kept.append(filter(other.name))
    return kept


def shadowing(format: str) -> str:
    return format + "!"


def main() -> None:
    print(format(5), format(5, width=2), sum([1, 2]), sum(hash), abs)
    f = filter("a")
    print(f, f.format(), f.matches("cat"), shadowing("x"), "format sum")
    print(type(f).__name__, "is its name", round(47))
    print(picked([filter("b")]), picked([filter("c")], filter("d")))
    print(f"{format(12)} {sum(hash)}", len(hash), max(hash))


if __name__ == "__main__":
    main()
