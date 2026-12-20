from dataclasses import dataclass
from typing import Generic, TypeVar


@dataclass
class Shape:
    name: str


T = TypeVar("T")
S = TypeVar("S", bound=Shape)


@dataclass
class Pair(Generic[T, S]):
    first: T
    second: S


@dataclass
class Box(Generic[T]):
    items: list[T]


def first(p: Pair) -> int:
    return 0


def count(p: Pair[int]) -> int:
    return 0


def main() -> None:
    print(first, count)


if __name__ == "__main__":
    main()
