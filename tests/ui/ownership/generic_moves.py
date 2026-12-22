from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")


@dataclass
class Point:
    x: int


def first(xs: list[T]) -> list[T]:
    return [xs[0]]


def main() -> None:
    print(first([1, 2]))
    print(first([Point(1)]))


if __name__ == "__main__":
    main()
