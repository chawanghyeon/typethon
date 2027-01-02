import math
import re
from decimal import Decimal


class Length:
    def __init__(self, meters: float) -> None:
        self.meters: float = meters

    def __floor__(self) -> int:
        return math.floor(self.meters)

    def __ceil__(self) -> int:
        return math.ceil(self.meters)


def main() -> None:
    xs: list[int | Decimal] = [1, Decimal(1), Decimal("0.5")]
    one: int | Decimal = xs[0]
    other: int | Decimal = xs[1]
    print(one == other, 1 in xs, xs.count(1), xs.index(Decimal(1)), len(set(xs)))
    print(1 in [Decimal(1)], 2 in [Decimal(1)])
    print(math.floor(Decimal("2.5")), math.ceil(Decimal("2.5")), math.floor(2.5), math.trunc(-2.5))
    print(math.floor(Length(3.7)), math.ceil(Length(3.2)))
    print(repr(re.RegexFlag(2)))


if __name__ == "__main__":
    main()
