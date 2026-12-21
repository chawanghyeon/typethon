from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Shape:
    sides: int


S = TypeVar("S", bound=Shape)


@dataclass
class Holder(Generic[T]):
    item: T


@dataclass
class Tray(Generic[S]):
    item: S


@dataclass
class Pairs(Holder[int, str]):
    extra: int


@dataclass
class Numbers(Tray[int]):
    extra: int


@dataclass
class Twice(Holder[T], Generic[T]):
    extra: int


def main() -> None:
    print(Holder(1), Tray(Shape(3)))


if __name__ == "__main__":
    main()
