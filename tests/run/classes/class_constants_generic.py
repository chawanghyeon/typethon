from dataclasses import dataclass
from typing import ClassVar, Generic, Self, TypeVar

from typethon import inout

T = TypeVar("T")
BASE = 10


@dataclass
class Box(Generic[T]):
    item: T
    ZERO = 0
    NAMES: ClassVar[tuple[str, ...]] = ("box", "crate")
    SCALE = BASE * 2

    def scaled(self) -> int:
        return self.SCALE + self.ZERO

    @classmethod
    def label(cls) -> str:
        return cls.NAMES[0]


@dataclass
class IntBox(Box[int]):
    ZERO = 5


@dataclass
class Named(Box[T]):
    SCALE = 7


class Counter:
    STEP = 2
    START = STEP * 5

    def __init__(self) -> None:
        self.n: int = self.START

    def bump(self: inout[Self]) -> int:
        self.n += self.STEP
        return self.n


class Fast(Counter):
    STEP = 10


def main() -> None:
    b = Box(1)
    print(b.scaled(), b.ZERO, Box.NAMES, Box.label())
    i = IntBox(3)
    print(i.scaled(), IntBox.ZERO, IntBox.NAMES, IntBox.label(), IntBox.SCALE)
    n = Named("x")
    print(n.scaled(), Named.SCALE)
    for k in range(Counter.STEP):
        print(k)
    c: Counter = Fast()
    print(c.bump(), c.bump(), Fast.START, Counter.START)
    xs = [1, 2, 3]
    print(xs[: Counter.STEP], sum(xs) * Fast.STEP)


if __name__ == "__main__":
    main()
