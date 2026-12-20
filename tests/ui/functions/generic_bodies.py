from collections.abc import Iterable
from typing import TypeVar

T = TypeVar("T")


def add(a: T, b: T) -> T:
    return a + b


def named(x: T) -> str:
    return x.name


def built(x: T) -> None:
    print(T(), x)


def tested(x: T) -> bool:
    return isinstance(x, T)


def counted(xs: Iterable[int]) -> int:
    return len(xs)


def main() -> None:
    pass


if __name__ == "__main__":
    main()
