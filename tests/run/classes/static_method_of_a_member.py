from enum import Enum
from typing import NamedTuple


class Unit(Enum):
    METER = "m"
    MILE = "mi"

    @staticmethod
    def rounded(n: int) -> int:
        return n // 10 * 10

    @classmethod
    def parse(cls, text: str) -> "Unit":
        return cls(text.strip())

    def show(self, n: int) -> str:
        return f"{self.rounded(n)}{self.value}/{self.parse(' m ').name}"


class Pair(NamedTuple):
    a: int
    b: int

    @staticmethod
    def twice(n: int) -> int:
        return 2 * n

    @classmethod
    def same(cls, n: int) -> "Pair":
        return cls(n, n)

    def grown(self) -> "Pair":
        return self.same(self.twice(self.a) + self.b)


def main() -> None:
    print(Unit.MILE.show(57), Unit.METER.rounded(19), Unit.METER.parse("mi"))
    p = Pair(1, 2)
    print(p.grown(), p.twice(4), p.same(3))
    units = [Unit.METER, Unit.MILE]
    print(units[1].rounded(n=25), [u.parse("m") for u in units])


if __name__ == "__main__":
    main()
