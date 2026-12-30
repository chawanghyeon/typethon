from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import ClassVar, NamedTuple

LOW = 1
SPAN = 100


class Kind(Enum):
    A = 1
    B = 2


@dataclass
class A:
    LOW: ClassVar[int] = 7
    HIGH: ClassVar[int] = LOW * 2 + SPAN
    USUAL: ClassVar[Kind] = Kind.B
    n: int = LOW
    m: int = field(default=HIGH)
    kind: Kind = USUAL
    k: int = n
    pair: tuple[int, int] = (LOW, k)
    made: list[int] = field(default_factory=lambda: [LOW])

    def more(self, by: int = LOW) -> int:
        return self.n + by + LOW


class P(NamedTuple):
    x: int = 3
    y: int = x


@dataclass
class B:
    n: int = LOW


@dataclass
class C(A):
    z: int = LOW


def main() -> None:
    print(A(), B(), P(), C(), A().more(), date(2024, 1, 2))


if __name__ == "__main__":
    main()
