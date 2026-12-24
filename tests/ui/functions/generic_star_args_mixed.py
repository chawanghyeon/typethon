from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def held(*items: list[T]) -> int:
    return len(items)


def total(xs: list[T], key: Callable[[T], float]) -> float:
    return sum((key(x) for x in xs), 0.0)


def half(n: int) -> float:
    return n / 2


def mixed() -> None:
    print(held([1], ["a"]))


def nothing() -> None:
    print(held())


def other_items() -> None:
    print(total(["a"], half))


def main() -> None:
    mixed()
    nothing()
    other_items()


if __name__ == "__main__":
    main()
