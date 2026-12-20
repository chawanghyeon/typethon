from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Base:
    x: int


@dataclass
class Both(Base, Generic[T]):
    y: T


@dataclass
class Twice(Generic[T, T]):
    y: T


@dataclass
class Concrete(Generic[int]):
    y: int


@dataclass
class Holder(Generic[T]):
    y: T


@dataclass
class Sub(Holder):
    z: int


def main() -> None:
    print(Holder(1))


if __name__ == "__main__":
    main()
