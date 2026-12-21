from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Shape:
    sides: int


S = TypeVar("S", bound=Shape)


@dataclass
class Tray(Generic[S]):
    item: S


@dataclass
class Numbers(Tray[int]):
    extra: int


@dataclass
class Holder(Generic[T]):
    item: T


@dataclass
class Named(Holder[T]):
    name: str


def main() -> None:
    print(Tray(Shape(3)), Named(1, "x"))


if __name__ == "__main__":
    main()
